// pygame.transform: scaled, turned and mirrored pictures.  The arithmetic gives the pixels
// of pygame: 16.16 fixed point numbers, and for smoothscale() the steps of its SSE version.
#pragma once

#include "mod_pygame_surface.hpp"

#if defined(__SSE2__)
#include <emmintrin.h>
#endif

namespace py::pygame::core {
struct Pixel3 {
  Uint8 part[3];
};
// f(a pixel of the right size): 1 to 4 bytes.
template <class F>
void by_size(const SDL_Surface* s, F f) {
  switch (s->format->BytesPerPixel) {
    case 1: f(Uint8{}); break;
    case 2: f(Uint16{}); break;
    case 3: f(Pixel3{}); break;
    default: f(Uint32{});
  }
}
template <class P>
P* row_of(const SDL_Surface* s, int y) { return reinterpret_cast<P*>(row(s, y)); }

// An empty picture with the pixel format, the colour key and the alpha of another.
inline SDL_Surface* made_like(SDL_Surface* s, int w, int h) {
  const SDL_PixelFormat* f = s->format;
  SDL_Surface* made = SDL_CreateRGBSurface(0, w, h, f->BitsPerPixel, f->Rmask, f->Gmask, f->Bmask, f->Amask);
  if (!made) fail_sdl();
  if (f->palette && made->format->palette) SDL_SetPaletteColors(made->format->palette, f->palette->colors, 0, f->palette->ncolors);
  Uint32 key;
  if (SDL_GetColorKey(s, &key) == 0) SDL_SetColorKey(made, SDL_TRUE | SDL_RLEACCEL, key);
  SDL_SetSurfaceAlphaMod(made, surface_alpha(s));
  SDL_SetSurfaceBlendMode(made, blend_mode(s));
  return made;
}

// Where the result goes: a new picture or the argument `dest_surface`.
template <class D>
Ref<Surface> target(SDL_Surface* s, int w, int h, const D& dest, bool same_format = true, const char* wrong_size = "Destination surface not the given width or height.") {
  if (is_none(dest)) return Surface::of(made_like(s, w, h));
  const Any x(dest);
  auto* d = as<Surface>(x);
  if (!d) throw_type_error("argument must be pygame.surface.Surface, not " + type_name_std(x));
  if (d->get()->w != w || d->get()->h != h) throw_error<ValueError>(wrong_size);
  if (same_format && d->get()->format->BytesPerPixel != s->format->BytesPerPixel)
    throw_error<ValueError>("Source and destination surfaces need the same format.");
  return Ref<Surface>(d);
}

template <class S>
Cell read_new_size(const S& size) {
  Cell c;
  if (!read_cell(size, c)) throw_type_error("size must be two numbers");
  if (c.x < 0 || c.y < 0) throw_error<ValueError>("Cannot scale to negative size");
  return c;
}
template <class F>
Cell read_factor(const SDL_Surface* s, const F& factor) {
  Point by;
  if (read_float(factor, by.x)) by.y = by.x;
  else if (!read_point(factor, by)) throw_type_error("factor should be either one number or a sequence of two numbers.");
  const Cell c{cut(static_cast<float>(s->w) * static_cast<float>(by.x)), cut(static_cast<float>(s->h) * static_cast<float>(by.y))};
  if (c.x < 0 || c.y < 0) throw_error<ValueError>("Cannot scale to negative size");
  return c;
}
template <class F>
double read_number(const F& value) {
  double d;
  if (!read_float(value, d)) throw_type_error("must be real number, not " + type_name(value).to_std());
  return static_cast<double>(static_cast<float>(d));  // pygame takes angles and factors as float
}

// Do the pixels of two locked pictures share no memory?
inline bool apart(const SDL_Surface* a, const SDL_Surface* b) { return row(a, a->h) <= row(b, 0) || row(b, b->h) <= row(a, 0); }

// A line with each pixel twice.
template <class P>
void double_line(const P* from, P* to, int count) {
  int x = 0;
#if defined(__SSE2__)
  if constexpr (sizeof(P) == 4)
    for (; x + 4 <= count; x += 4) {
      const __m128i four = _mm_loadu_si128(reinterpret_cast<const __m128i*>(from + x));
      _mm_storeu_si128(reinterpret_cast<__m128i*>(to + 2 * x), _mm_unpacklo_epi32(four, four));
      _mm_storeu_si128(reinterpret_cast<__m128i*>(to + 2 * x + 4), _mm_unpackhi_epi32(four, four));
    }
#endif
  for (; x < count; ++x) to[2 * x] = to[2 * x + 1] = from[x];
}

inline void stretch(SDL_Surface* s, SDL_Surface* d) {
  if (!s->w || !s->h || !d->w || !d->h) return;
  const Pixels lock(s), lock_to(d);
  std::vector<int> from(static_cast<std::size_t>(d->w));
  for (int x = 0; x < d->w; ++x) from[static_cast<std::size_t>(x)] = static_cast<int>(std::int64_t{x} * s->w / d->w);
  const bool separate = apart(s, d);
  by_size(s, [&]<class P>(P) {
    for (int y = 0, last = -1; y < d->h; ++y) {
      const int line = static_cast<int>(std::int64_t{y} * s->h / d->h);
      const P* source = row_of<P>(s, line);
      P* to = row_of<P>(d, y);
      if (std::exchange(last, line) == line && separate) {  // the same line again
        std::memcpy(to, row_of<P>(d, y - 1), static_cast<std::size_t>(d->w) * sizeof(P));
        continue;
      }
      if (separate && d->w == 2 * s->w) double_line(source, to, s->w);
      else for (int x = 0; x < d->w; ++x) to[x] = source[from[static_cast<std::size_t>(x)]];
    }
  });
}

// ---- Smooth scaling ----------------------------------------------------------------------
// Along one direction: `count` elements of n bytes become `made` elements; n is a multiple of 4.
inline void shrink(const Uint8* s, std::ptrdiff_t step, int count, Uint8* d, std::ptrdiff_t d_step, int made, std::size_t n) {
  using Four [[gnu::vector_size(16)]] = std::uint32_t;
  using Bytes4 [[gnu::vector_size(4)]] = Uint8;
  const auto load = [](const Uint8* from) {
    Bytes4 v;
    std::memcpy(&v, from, 4);
    return __builtin_convertvector(v, Four);
  };
  constexpr int one = 0x4000;
  const int space = static_cast<int>(std::int64_t{one} * count / made);
  const std::uint32_t share = 0x40000000u / static_cast<std::uint32_t>(space);
  Four single{};
  std::vector<Four> many(n > 4 ? n / 4 : 0);
  Four* const sum = n > 4 ? many.data() : &single;
  int left = space, done = 0;
  for (int i = 0; i < count && done < made; ++i, s += step) {
    if (left > one) {
      for (std::size_t k = 0; k < n; k += 4) sum[k / 4] += load(s + k);
      left -= one;
      continue;
    }
    const std::uint32_t now = static_cast<std::uint32_t>(left), rest = static_cast<std::uint32_t>(one - left);
    for (std::size_t k = 0; k < n; k += 4) {
      const Four v = load(s + k) * 4u;
      Four out = ((sum[k / 4] + (v * now >> 16)) * share) >> 16;
      const Four high = reinterpret_cast<Four>(out > 255u);
      out = (out & ~high) | (high & 255u);
      const Bytes4 bytes = __builtin_convertvector(out, Bytes4);
      std::memcpy(d + k, &bytes, 4);
      sum[k / 4] = v * rest >> 16;
    }
    left = space - static_cast<int>(rest), d += d_step, ++done;
  }
}
struct Mix {  // of two neighbours
  std::ptrdiff_t a, b;
  int second;
};
inline std::vector<Mix> mixes(std::ptrdiff_t step, int count, int made) {
  std::vector<Mix> out(static_cast<std::size_t>(made));
  for (int i = 0; i < made; ++i) {
    const std::int64_t at = std::int64_t{i} * (count - 1), a = at / made;
    out[static_cast<std::size_t>(i)] = {a * step, (a + 1 < count ? a + 1 : a) * step, static_cast<int>(256 * (at % made) / made)};
  }
  return out;
}
inline void expand(const Uint8* s, const std::vector<Mix>& how, Uint8* d, std::ptrdiff_t d_step, std::size_t n) {
  using Half [[gnu::vector_size(16)]] = Uint16;  // two parts of a pixel at once: 255 * 256 fits into 16 bits
  const auto mix = [](auto a, auto b, auto first, auto second) { return a * first + b * second; };
  for (const Mix& m : how) {
    const Uint8 *a = s + m.a, *b = s + m.b;
    const Uint32 second = static_cast<Uint32>(m.second), first = 256 - second;
    std::size_t k = 0;
    for (; k + 16 <= n; k += 16) {
      Half x, y;
      std::memcpy(&x, a + k, 16), std::memcpy(&y, b + k, 16);
      const auto f = static_cast<Uint16>(first), g = static_cast<Uint16>(second);
      const Half even = mix(x & 255, y & 255, f, g) >> 8, odd = mix(x >> 8, y >> 8, f, g) & 0xff00;
      const Half out = even | odd;
      std::memcpy(d + k, &out, 16);
    }
    for (; k < n; k += 4) {
      constexpr Uint32 pair = 0xff00ff;
      Uint32 x, y;
      std::memcpy(&x, a + k, 4), std::memcpy(&y, b + k, 4);
      const Uint32 out = (mix(x & pair, y & pair, first, second) >> 8 & pair) | (mix(x >> 8 & pair, y >> 8 & pair, first, second) & ~pair);
      std::memcpy(d + k, &out, 4);
    }
    d += d_step;
  }
}
inline void smooth_lines(const Uint8* s, std::ptrdiff_t pitch, int count, Uint8* d, std::ptrdiff_t d_pitch, int made, std::size_t n) {
  if (made < count) shrink(s, pitch, count, d, d_pitch, made, n);
  else if (made > count) expand(s, mixes(pitch, count, made), d, d_pitch, n);
  else for (int y = 0; y < made; ++y) std::memcpy(d + y * d_pitch, s + y * pitch, n);
}
inline void smooth_columns(const Uint8* s, std::ptrdiff_t pitch, int count, Uint8* d, std::ptrdiff_t d_pitch, int made, int lines) {
  const std::vector<Mix> how = made > count ? mixes(4, count, made) : std::vector<Mix>();
  for (int y = 0; y < lines; ++y, s += pitch, d += d_pitch) {
    if (how.empty()) shrink(s, 4, count, d, 4, made, 4);
    else expand(s, how, d, 4, 4);
  }
}
inline void smooth_stretch(SDL_Surface* s, SDL_Surface* d) {
  if (s->format->BytesPerPixel < 3 || d->format->BytesPerPixel < 3) throw_error<ValueError>("Only 24-bit or 32-bit surfaces can be smoothly scaled");
  if (!s->w || !s->h || !d->w || !d->h) return;
  const Pixels lock(s), lock_to(d);
  // Two pictures with 4 bytes for a pixel: pygame takes the bytes as they are, whatever they mean.
  const bool same = s->format->BytesPerPixel == 4 && d->format->BytesPerPixel == 4;
  if (same && apart(s, d)) {
    const std::size_t wide = static_cast<std::size_t>(d->w) * 4;
    if (s->w == d->w) return smooth_lines(row(s, 0), s->pitch, s->h, row(d, 0), d->pitch, d->h, wide);
    if (s->h == d->h) return smooth_columns(row(s, 0), s->pitch, s->w, row(d, 0), d->pitch, d->w, s->h);
    std::vector<Uint8> middle(wide * static_cast<std::size_t>(s->h));
    const auto line = static_cast<std::ptrdiff_t>(wide);
    smooth_columns(row(s, 0), s->pitch, s->w, middle.data(), line, d->w, s->h);
    return smooth_lines(middle.data(), line, s->h, row(d, 0), d->pitch, d->h, wide);
  }
  const auto bytes = [](int w, int h) { return static_cast<std::size_t>(w) * static_cast<std::size_t>(h) * 4; };
  // R, G, B, A in this order
  std::vector<Uint8> now(bytes(s->w, s->h));
  const bool quick = WholeBytes::of(s->format), quick_to = WholeBytes::of(d->format);
  if (same) for (int y = 0; y < s->h; ++y) std::memcpy(now.data() + bytes(s->w, y), row(s, y), bytes(s->w, 1));
  else for (int y = 0, k = 0; y < s->h; ++y)
    for (int x = 0; x < s->w; ++x, k += 4) {
      const SDL_Color c = quick ? WholeBytes{s->format}.read(row_of<Uint32>(s, y)[x]) : color_at(s, x, y);
      std::memcpy(now.data() + k, &c, 4);
    }
  const std::ptrdiff_t old_line = std::ptrdiff_t{s->w} * 4, line = std::ptrdiff_t{d->w} * 4;
  if (s->w != d->w) {
    std::vector<Uint8> next(bytes(d->w, s->h));
    smooth_columns(now.data(), old_line, s->w, next.data(), line, d->w, s->h);
    now.swap(next);
  }
  if (s->h != d->h) {
    std::vector<Uint8> next(bytes(d->w, d->h));
    smooth_lines(now.data(), line, s->h, next.data(), line, d->h, static_cast<std::size_t>(line));
    now.swap(next);
  }
  if (same) {
    for (int y = 0; y < d->h; ++y) std::memcpy(row(d, y), now.data() + bytes(d->w, y), bytes(d->w, 1));
    return;
  }
  for (int y = 0, k = 0; y < d->h; ++y)
    for (int x = 0; x < d->w; ++x, k += 4) {
      SDL_Color c;
      std::memcpy(&c, now.data() + k, 4);
      if (quick_to) row_of<Uint32>(d, y)[x] = WholeBytes{d->format}.write(c);
      else set_pixel(d, x, y, mapped(d, c));
    }
}

// ---- Turning -----------------------------------------------------------------------------
inline SDL_Surface* quarter_turns(SDL_Surface* s, int turns) {  // against the clock
  SDL_Surface* d = turns % 2 ? made_like(s, s->h, s->w) : made_like(s, s->w, s->h);
  const Pixels lock(s), lock_to(d);
  by_size(s, [&]<class P>(P) {
    if (turns % 2 == 0) {
      for (int y = 0; y < d->h; ++y) {
        const P* from = row_of<P>(s, turns == 0 ? y : s->h - 1 - y);
        if (turns == 0) std::copy(from, from + s->w, row_of<P>(d, y));
        else std::reverse_copy(from, from + s->w, row_of<P>(d, y));
      }
      return;
    }
    constexpr int block = 32;  // the lines of a block stay in the cache
    const std::ptrdiff_t down = turns == 1 ? s->pitch : -std::ptrdiff_t{s->pitch};
    for (int left = 0; left < d->w; left += block)
      for (int y = 0; y < d->h; ++y) {
        P* to = row_of<P>(d, y);
        const int right = std::min(left + block, d->w);
        const Uint8* from = reinterpret_cast<const Uint8*>(turns == 1 ? row_of<P>(s, left) + (s->w - 1 - y) : row_of<P>(s, s->h - 1 - left) + y);
        for (int x = left; x < right; ++x, from += down) to[x] = *reinterpret_cast<const P*>(from);
      }
  });
  return d;
}
// Keeps the numbers x from `first` to `last` with 0 <= at + step * x <= most.
inline void keep_inside(std::int64_t at, std::int64_t step, std::int64_t most, std::int64_t& first, std::int64_t& last) {
  if (step < 0) at = most - at, step = -step;
  if (most < at || (step == 0 && at < 0)) return void(last = first - 1);
  if (step == 0) return;
  if (at < 0) first = std::max(first, (-at + step - 1) / step);
  last = std::min(last, (most - at) / step);
}
inline SDL_Surface* turned(SDL_Surface* s, double angle) {
  if (!s->w || !s->h) return made_like(s, s->w, s->h);
  const double a = angle * .01745329251929, sa = std::sin(a), ca = std::cos(a);
  const double cx = ca * s->w, cy = ca * s->h, sx = sa * s->w, sy = sa * s->h;
  const int w = cut(std::max({std::abs(cx + sy), std::abs(cx - sy), std::abs(-cx + sy), std::abs(-cx - sy)}));
  const int h = cut(std::max({std::abs(sx + cy), std::abs(sx - cy), std::abs(-sx + cy), std::abs(-sx - cy)}));
  SDL_Surface* d = made_like(s, w, h);
  if (!w || !h) return d;
  const Pixels lock(s), lock_to(d);
  Uint32 ground;
  if (SDL_GetColorKey(s, &ground) != 0) ground = pixel(s, 0, 0) & ~s->format->Amask;
  using Wide = std::int64_t;
  const Wide step_y = cut(sa * 65536), step_x = cut(ca * 65536);
  const Wide start_x = (Wide{w} << 15) - static_cast<Wide>(ca * static_cast<double>(Wide{w - 1} << 15)) + (Wide{s->w - w} << 15);
  const Wide start_y = (Wide{h} << 15) - static_cast<Wide>(sa * static_cast<double>(Wide{w - 1} << 15)) + (Wide{s->h - h} << 15);
  const Wide end_x = (Wide{s->w} << 16) - 1, end_y = (Wide{s->h} << 16) - 1;
  by_size(s, [&]<class P>(P) {
    P empty;
    std::memcpy(&empty, reinterpret_cast<const Uint8*>(&ground) + (SDL_BYTEORDER == SDL_LIL_ENDIAN ? 0 : 4 - sizeof(P)), sizeof(P));
    for (int y = 0; y < h; ++y) {
      const Wide up = h / 2 - y;
      Wide at_x = start_x + step_y * up, at_y = start_y - step_x * up;
      P* to = row_of<P>(d, y);
      Wide first = 0, last = w - 1;
      keep_inside(at_x, step_x, end_x, first, last), keep_inside(at_y, step_y, end_y, first, last);
      if (first > last) {
        std::fill_n(to, w, empty);
        continue;
      }
      std::fill_n(to, first, empty);
      at_x += step_x * first, at_y += step_y * first;
      for (Wide x = first; x <= last; ++x, at_x += step_x, at_y += step_y) to[x] = row_of<P>(s, static_cast<int>(at_y >> 16))[at_x >> 16];
      std::fill_n(to + last + 1, w - 1 - last, empty);
    }
  });
  return d;
}

// Between the four neighbours of a point; ex and ey are the 16 bits after the point.
inline Uint32 between(Uint32 a, Uint32 b, Uint32 c, Uint32 d, int ex, int ey) {
#if defined(__SSE2__)
  // All parts at once.  _mm_mulhi_epi16 takes ex for ex - 65536 from 32768 on, hence the second addend.
  const auto toward = [](__m128i from, __m128i to, int e) {
    const __m128i way = _mm_sub_epi16(to, from), by = _mm_set1_epi16(static_cast<short>(e));
    return _mm_and_si128(_mm_add_epi16(_mm_add_epi16(_mm_mulhi_epi16(way, by), _mm_and_si128(way, _mm_srai_epi16(by, 15))), from), _mm_set1_epi16(255));
  };
  const auto two = [](Uint32 high, Uint32 low) {
    return _mm_unpacklo_epi8(_mm_unpacklo_epi32(_mm_cvtsi32_si128(static_cast<int>(high)), _mm_cvtsi32_si128(static_cast<int>(low))), _mm_setzero_si128());
  };
  const __m128i lines = toward(two(a, c), two(b, d), ex);
  return static_cast<Uint32>(_mm_cvtsi128_si32(_mm_packus_epi16(toward(lines, _mm_srli_si128(lines, 8), ey), _mm_setzero_si128())));
#else
  Uint32 out = 0;
  for (int k = 0; k < 32; k += 8) {
    const auto part = [k](Uint32 v) { return static_cast<int>(v >> k & 255); };
    const int above = ((((part(b) - part(a)) * ex) >> 16) + part(a)) & 255, below = ((((part(d) - part(c)) * ex) >> 16) + part(c)) & 255;
    out |= static_cast<Uint32>(((((below - above) * ey) >> 16) + above) & 255) << k;
  }
  return out;
#endif
}
inline void turn_and_zoom(const SDL_Surface* s, SDL_Surface* d, double sin_z, double cos_z) {
  using Wide = std::int64_t;
  const Wide step_y = cut(sin_z), step_x = cut(cos_z);
  const int half_w = d->w / 2, half_h = d->h / 2, last_x = s->w - 1, last_y = s->h - 1;
  const Wide start_x = (Wide{half_w} << 16) - step_x * half_w + (Wide{s->w - d->w} << 15);
  const Wide start_y = (Wide{half_h} << 16) - step_y * half_w + (Wide{s->h - d->h} << 15);
  const auto at = [s](int x, int y) { return row_of<Uint32>(s, y)[x]; };
  for (int j = 0; j < d->h; ++j) {
    Wide px = start_x + step_y * (half_h - j), py = start_y - step_x * (half_h - j);
    Uint32* to = row_of<Uint32>(d, j);
    for (int i = 0; i < d->w; ++i, px += step_x, py += step_y) {
      const Wide wide_x = px >> 16, wide_y = py >> 16;
      if (wide_x < -1 || wide_y < -1 || wide_x > last_x || wide_y > last_y) {
        to[i] = 0;
        continue;
      }
      const int x = static_cast<int>(wide_x), y = static_cast<int>(wide_y), ex = static_cast<int>(px & 0xffff), ey = static_cast<int>(py & 0xffff);
      const bool side_x = x < 0 || x == last_x, side_y = y < 0 || y == last_y;
      if (!side_x && !side_y) {
        to[i] = between(at(x, y), at(x + 1, y), at(x, y + 1), at(x + 1, y + 1), ex, ey);
      } else if (side_x && side_y) {
        to[i] = at(std::max(x, 0), std::max(y, 0));
      } else {  // each edge has a way of its own
        const Uint32 a = at(std::max(x, 0), std::max(y, 0)), b = side_y ? at(x + 1, std::max(y, 0)) : at(std::max(x, 0), y + 1);
        if (x < 0 || y < 0) to[i] = between(a, a, a, b, ex, ey);
        else if (side_x) to[i] = between(a, a, b, b, ex, ey);
        else to[i] = between(a, b, b, b, ex, ey);
      }
    }
  }
}
inline void zoomed(const SDL_Surface* s, SDL_Surface* d) {
  const auto places = [](int from, int to) {  // for each new pixel: the old one, and how far to the next
    const int step = static_cast<int>(65536.0 * (from - 1) / to);
    std::vector<std::pair<int, int>> out(static_cast<std::size_t>(to));
    int at = 0, whole = 0;
    for (auto& place : out) place = {whole, at & 0xffff}, at = (at & 0xffff) + step, whole += at >> 16;
    return out;
  };
  const auto xs = places(s->w, d->w), ys = places(s->h, d->h);
  for (int j = 0; j < d->h; ++j) {
    const auto [y, ey] = ys[static_cast<std::size_t>(j)];
    const Uint32 *first = row_of<Uint32>(s, y), *second = row_of<Uint32>(s, std::min(y + 1, s->h - 1));
    Uint32* to = row_of<Uint32>(d, j);
    for (int i = 0; i < d->w; ++i) {
      const auto [x, ex] = xs[static_cast<std::size_t>(i)];
      const int next = std::min(x + 1, s->w - 1);
      to[i] = between(first[x], first[next], second[x], second[next], ex, ey);
    }
  }
}
}  // namespace py::pygame::core

namespace py::pygame_transform {
using pygame::Surface;

template <class S, class D = NoneType>
Ref<Surface> scale(const Ref<Surface>& surface, const S& size, const D& dest_surface = D()) {
  const auto c = pygame::core::read_new_size(size);
  auto made = pygame::core::target(surface->get(), c.x, c.y, dest_surface);
  pygame::core::stretch(surface->get(), made->get());
  return made;
}
template <class F, class D = NoneType>
Ref<Surface> scale_by(const Ref<Surface>& surface, const F& factor, const D& dest_surface = D()) {
  const auto c = pygame::core::read_factor(surface->get(), factor);
  auto made = pygame::core::target(surface->get(), c.x, c.y, dest_surface);
  pygame::core::stretch(surface->get(), made->get());
  return made;
}
template <class S, class D = NoneType>
Ref<Surface> smoothscale(const Ref<Surface>& surface, const S& size, const D& dest_surface = D()) {
  const auto c = pygame::core::read_new_size(size);
  auto made = pygame::core::target(surface->get(), c.x, c.y, dest_surface, false);
  pygame::core::smooth_stretch(surface->get(), made->get());
  return made;
}
template <class F, class D = NoneType>
Ref<Surface> smoothscale_by(const Ref<Surface>& surface, const F& factor, const D& dest_surface = D()) {
  const auto c = pygame::core::read_factor(surface->get(), factor);
  auto made = pygame::core::target(surface->get(), c.x, c.y, dest_surface, false);
  pygame::core::smooth_stretch(surface->get(), made->get());
  return made;
}

template <class A>
Ref<Surface> rotate(const Ref<Surface>& surface, const A& angle) {
  const double a = pygame::core::read_number(angle);
  if (!std::isfinite(a)) pygame::core::fail("Parameter 'width' is invalid");
  if (std::fmod(a, 90.0) == 0) return Surface::of(pygame::core::quarter_turns(surface->get(), (static_cast<int>(std::fmod(a, 360.0) / 90.0) + 4) % 4));
  return Surface::of(pygame::core::turned(surface->get(), a));
}
template <class A, class F>
Ref<Surface> rotozoom(const Ref<Surface>& surface, const A& angle, const F& scale) {
  const double degrees = pygame::core::read_number(angle), factor = pygame::core::read_number(scale);
  SDL_Surface* s = surface->get();
  if (factor == 0 || !s->w || !s->h) return Surface::of(pygame::core::made_like(s, 0, 0));
  const double zoom = std::max(factor, .001);
  // The work is done with 32 bits for a pixel.
  const bool wide = s->format->BytesPerPixel == 4;
  const auto source = wide ? surface : Surface::of(SDL_ConvertSurfaceFormat(s, SDL_PIXELFORMAT_ABGR8888, 0));
  const auto* f = source->get()->format;
  int w, h;
  double sin_z = 0, cos_z = 0;
  const bool turn = std::abs(degrees) > .001;
  if (turn) {
    const double a = degrees * (std::numbers::pi / 180), sz = std::sin(a) * zoom, cz = std::cos(a) * zoom;
    sin_z = std::sin(a) * (65536.0 / zoom), cos_z = std::cos(a) * (65536.0 / zoom);
    const double x = s->w / 2, y = s->h / 2, cx = cz * x, cy = cz * y, sx = sz * x, sy = sz * y;  // NOLINT: whole halves
    w = 2 * std::max(1, pygame::core::cut(std::ceil(std::max({std::abs(cx + sy), std::abs(cx - sy), std::abs(-cx + sy), std::abs(-cx - sy)}))));
    h = 2 * std::max(1, pygame::core::cut(std::ceil(std::max({std::abs(sx + cy), std::abs(sx - cy), std::abs(-sx + cy), std::abs(-sx - cy)}))));
  } else {
    w = std::max(1, pygame::core::cut(s->w * zoom)), h = std::max(1, pygame::core::cut(s->h * zoom));
  }
  SDL_Surface* made = SDL_CreateRGBSurface(0, w, h, 32, f->Rmask, f->Gmask, f->Bmask, f->Amask);
  if (!made) pygame::core::fail_sdl();
  if (!f->Amask) SDL_SetSurfaceBlendMode(made, SDL_BLENDMODE_NONE);
  auto out = Surface::of(made);
  const pygame::core::Pixels lock(source->get()), lock_to(made);
  if (turn) pygame::core::turn_and_zoom(source->get(), made, sin_z, cos_z);
  else pygame::core::zoomed(source->get(), made);
  return out;
}

inline Ref<Surface> flip(const Ref<Surface>& surface, const Int& flip_x, const Int& flip_y) {
  SDL_Surface* s = surface->get();
  SDL_Surface* made = pygame::core::made_like(s, s->w, s->h);
  auto out = Surface::of(made);
  const pygame::core::Pixels lock(s), lock_to(made);
  const bool over_x = flip_x != 0, over_y = flip_y != 0;
  pygame::core::by_size(s, [&]<class P>(P) {
    for (int y = 0; y < s->h; ++y) {
      const P* from = pygame::core::row_of<P>(s, over_y ? s->h - 1 - y : y);
      P* to = pygame::core::row_of<P>(made, y);
      if (over_x) std::reverse_copy(from, from + s->w, to);
      else std::copy(from, from + s->w, to);
    }
  });
  return out;
}

template <class D = NoneType>
Ref<Surface> scale2x(const Ref<Surface>& surface, const D& dest_surface = D()) {
  SDL_Surface* s = surface->get();
  auto out = pygame::core::target(s, s->w * 2, s->h * 2, dest_surface, true, "Destination surface not 2x bigger.");
  SDL_Surface* made = out->get();
  const pygame::core::Pixels lock(s), lock_to(made);
  const auto at = [s](int x, int y) { return pygame::core::pixel(s, std::clamp(x, 0, s->w - 1), std::clamp(y, 0, s->h - 1)); };
  for (int y = 0; y < s->h; ++y)
    for (int x = 0; x < s->w; ++x) {
      const Uint32 up = at(x, y - 1), left = at(x - 1, y), mid = at(x, y), right = at(x + 1, y), down = at(x, y + 1);
      const bool corner = up != down && left != right;
      pygame::core::set_pixel(made, 2 * x, 2 * y, corner && left == up ? left : mid);
      pygame::core::set_pixel(made, 2 * x + 1, 2 * y, corner && up == right ? right : mid);
      pygame::core::set_pixel(made, 2 * x, 2 * y + 1, corner && left == down ? left : mid);
      pygame::core::set_pixel(made, 2 * x + 1, 2 * y + 1, corner && down == right ? right : mid);
    }
  return out;
}

template <class R>
Ref<Surface> chop(const Ref<Surface>& surface, const R& rect) {
  SDL_Rect r;
  if (!pygame::core::read_rect(rect, r)) throw_type_error("Rect argument is invalid");
  SDL_Surface* s = surface->get();
  if (std::int64_t{r.x} + r.w > s->w) r.w = std::min(std::max(s->w - std::max(r.x, 0), 0), r.w);
  if (std::int64_t{r.y} + r.h > s->h) r.h = std::min(std::max(s->h - std::max(r.y, 0), 0), r.h);
  if (r.x < 0) r.w += r.x, r.x = 0;
  if (r.y < 0) r.h += r.y, r.y = 0;
  SDL_Surface* made = pygame::core::made_like(s, s->w - r.w, s->h - r.h);
  auto out = Surface::of(made);
  const pygame::core::Pixels lock(s), lock_to(made);
  for (int y = 0, to_y = 0; y < s->h; ++y) {
    if (y >= r.y && y < r.y + r.h) continue;
    for (int x = 0, to_x = 0; x < s->w; ++x)
      if (x < r.x || x >= r.x + r.w) pygame::core::set_pixel(made, to_x++, to_y, pygame::core::pixel(s, x, y));
    ++to_y;
  }
  return out;
}

template <class R = NoneType>
Tuple<Int, Int, Int, Int> average_color(const Ref<Surface>& surface, const R& rect = R(), const Any& consider_alpha = false) {
  SDL_Surface* s = surface->get();
  SDL_Rect r{0, 0, s->w, s->h};
  if (!is_none(rect) && !pygame::core::read_rect(rect, r)) throw_type_error("Rect argument is invalid");
  if (r.x < 0) r.w += r.x, r.x = 0;
  if (r.y < 0) r.h += r.y, r.y = 0;
  r.w = std::min(r.w, s->w - r.x), r.h = std::min(r.h, s->h - r.y);
  std::int64_t red = 0, green = 0, blue = 0, alpha = 0, count = 0;
  const bool weigh = bool_(consider_alpha);
  if (!s->format->palette) {
    const pygame::core::Pixels lock(s);
    for (int y = r.y; y < r.y + r.h; ++y)
      for (int x = r.x; x < r.x + r.w; ++x, ++count) {
        const SDL_Color c = pygame::core::raw_color(s->format, pygame::core::pixel(s, x, y));
        const int a = s->format->Amask ? c.a : 0, by = weigh ? a : 1;
        red += c.r * by, green += c.g * by, blue += c.b * by, alpha += a;
      }
  }
  const auto part = [](std::int64_t sum, std::int64_t n) { return Int(n ? sum / n : 0); };
  const std::int64_t n = weigh ? alpha : count;
  return {part(red, n), part(green, n), part(blue, n), part(alpha, count)};
}

template <class D = NoneType>
Ref<Surface> grayscale(const Ref<Surface>& surface, const D& dest_surface = D()) {
  SDL_Surface* s = surface->get();
  auto out = pygame::core::target(s, s->w, s->h, dest_surface, true, "Destination surface must be the same size as source surface.");
  SDL_Surface* made = out->get();
  const pygame::core::Pixels lock(s), lock_to(made);
  for (int y = 0; y < s->h; ++y)
    for (int x = 0; x < s->w; ++x) {
      if (s->format->palette) {
        pygame::core::set_pixel(made, x, y, 0);
        continue;
      }
      const SDL_Color c = pygame::core::color_at(s, x, y);
      const auto grey = static_cast<Uint8>(.299 * c.r + .587 * c.g + .114 * c.b);
      pygame::core::set_pixel(made, x, y, pygame::core::mapped(made, {grey, grey, grey, c.a}));
    }
  return out;
}
}  // namespace py::pygame_transform
