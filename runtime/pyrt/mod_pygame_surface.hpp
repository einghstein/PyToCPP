// pygame.Surface: a picture, kept in an SDL_Surface.  A subsurface shares the pixels of its
// parent.  Most blits are SDL's own; pictures with an alpha channel and the BLEND_ flags are
// blended here, with the arithmetic of pygame.
#pragma once

#include "mod_pygame_rect.hpp"

namespace py::pygame {
namespace core {

// ---- Pixels ------------------------------------------------------------------------------
inline Uint8* row(const SDL_Surface* s, int y) { return static_cast<Uint8*>(s->pixels) + static_cast<std::ptrdiff_t>(y) * s->pitch; }
inline Uint32 pixel(const SDL_Surface* s, int x, int y) {
  const int size = s->format->BytesPerPixel;
  const Uint8* at = row(s, y) + static_cast<std::ptrdiff_t>(x) * size;
  switch (size) {
    case 1: return *at;
    case 2: { Uint16 v; std::memcpy(&v, at, 2); return v; }
    case 3: return SDL_BYTEORDER == SDL_LIL_ENDIAN ? at[0] | at[1] << 8 | at[2] << 16 : at[2] | at[1] << 8 | at[0] << 16;
    default: { Uint32 v; std::memcpy(&v, at, 4); return v; }
  }
}
inline void set_pixel(SDL_Surface* s, int x, int y, Uint32 v) {
  const int size = s->format->BytesPerPixel;
  Uint8* at = row(s, y) + static_cast<std::ptrdiff_t>(x) * size;
  switch (size) {
    case 1: *at = Uint8(v); break;
    case 2: { const Uint16 half = Uint16(v); std::memcpy(at, &half, 2); break; }
    case 3:
      if (SDL_BYTEORDER == SDL_LIL_ENDIAN) at[0] = Uint8(v), at[1] = Uint8(v >> 8), at[2] = Uint8(v >> 16);
      else at[2] = Uint8(v), at[1] = Uint8(v >> 8), at[0] = Uint8(v >> 16);
      break;
    default: std::memcpy(at, &v, 4);
  }
}
// SDL_FillRect writes past the cache of the processor, which takes three times as long for small areas
// and half as long for the whole screen.
inline void fill_box(SDL_Surface* s, const SDL_Rect& r, Uint32 v) {
  SDL_Rect in;
  if (s->format->BytesPerPixel != 4 || SDL_MUSTLOCK(s) || static_cast<std::int64_t>(r.w) * r.h > 100000) {
    if (SDL_FillRect(s, &r, v) < 0) fail_sdl();
  } else if (SDL_IntersectRect(&r, &s->clip_rect, &in)) {
    for (int y = in.y; y < in.y + in.h; ++y) std::fill_n(reinterpret_cast<Uint32*>(row(s, y)) + in.x, in.w, v);
  }
}
inline SDL_Color color_at(const SDL_Surface* s, int x, int y) {
  SDL_Color c;
  SDL_GetRGBA(pixel(s, x, y), s->format, &c.r, &c.g, &c.b, &c.a);
  return c;
}
inline Uint32 mapped(const SDL_Surface* s, SDL_Color c) { return SDL_MapRGBA(s->format, c.r, c.g, c.b, c.a); }

// The parts as they are in the pixel, 80 where color_at() widens the 5 bits to 82.
inline SDL_Color raw_color(const SDL_PixelFormat* f, Uint32 v) {
  if (f->palette) {
    SDL_Color c = v < static_cast<Uint32>(f->palette->ncolors) ? f->palette->colors[v] : SDL_Color{0, 0, 0, 255};
    return c.a = 255, c;
  }
  return {Uint8((v & f->Rmask) >> f->Rshift << f->Rloss), Uint8((v & f->Gmask) >> f->Gshift << f->Gloss), Uint8((v & f->Bmask) >> f->Bshift << f->Bloss),
          f->Amask ? Uint8((v & f->Amask) >> f->Ashift << f->Aloss) : Uint8(255)};
}

// 32-bit pixels with a whole byte for each part: no need to ask SDL about every pixel.
struct WholeBytes {
  const SDL_PixelFormat* f;
  static bool of(const SDL_PixelFormat* f) {
    return f->BytesPerPixel == 4 && !f->Rloss && !f->Gloss && !f->Bloss && (!f->Amask || !f->Aloss);
  }
  SDL_Color read(Uint32 v) const {
    return {Uint8(v >> f->Rshift), Uint8(v >> f->Gshift), Uint8(v >> f->Bshift), f->Amask ? Uint8(v >> f->Ashift) : Uint8(255)};
  }
  Uint32 write(SDL_Color c) const {
    return Uint32{c.r} << f->Rshift | Uint32{c.g} << f->Gshift | Uint32{c.b} << f->Bshift | (f->Amask ? Uint32{c.a} << f->Ashift : 0);
  }
};

// A surface with run-length encoding has to be locked while its pixels are used.
class Pixels {
 public:
  explicit Pixels(SDL_Surface* s) : s_(SDL_MUSTLOCK(s) ? s : nullptr) { if (s_ && SDL_LockSurface(s_) < 0) fail_sdl(); }
  ~Pixels() { if (s_) SDL_UnlockSurface(s_); }
  Pixels(const Pixels&) = delete;
  Pixels& operator=(const Pixels&) = delete;

 private:
  SDL_Surface* s_;
};

// The pixel value of a colour argument: a number is the value itself.
template <class T>
Uint32 read_mapped(const SDL_Surface* s, const T& color) {
  if constexpr (std::same_as<T, Int>) {
    const std::int64_t v = color.to_i64();
    if (v < -2147483648LL || v > 0xffffffffLL) bad_color();
    return static_cast<Uint32>(v);
  } else if constexpr (std::integral<T>) {
    return read_mapped(s, Int(color));
  } else if constexpr (std::same_as<T, Any>) {
    if (is_int(color)) return read_mapped(s, color.as_int());
  }
  SDL_Color c;
  if (!read_color(color, c)) throw_type_error("invalid color argument");
  return mapped(s, c);
}

// ---- Blits -------------------------------------------------------------------------------
inline bool has_alpha(const SDL_Surface* s) { return s->format->Amask != 0; }
inline SDL_BlendMode blend_mode(SDL_Surface* s) {
  SDL_BlendMode mode = SDL_BLENDMODE_NONE;
  SDL_GetSurfaceBlendMode(s, &mode);
  return mode;
}
inline Uint8 surface_alpha(SDL_Surface* s) {
  Uint8 a = 255;
  SDL_GetSurfaceAlphaMod(s, &a);
  return a;
}

// One pixel of `dest op source`.
inline void combine(SDL_Color& d, SDL_Color s, int flags, bool dest_alpha, bool limit = true) {
  const auto each = [&](auto f, bool all) {
    d.r = Uint8(f(d.r, s.r)), d.g = Uint8(f(d.g, s.g)), d.b = Uint8(f(d.b, s.b));
    if (all) d.a = Uint8(f(d.a, s.a));
  };
  switch (flags) {
    case 0:
      if (dest_alpha && !d.a) {
        d = s;
      } else {
        const auto mix = [&](int to, int from) { return Uint8(((to << 8) + (from - to) * s.a + from) >> 8); };
        d.r = mix(d.r, s.r), d.g = mix(d.g, s.g), d.b = mix(d.b, s.b);
        d.a = Uint8(s.a + d.a - s.a * d.a / 255);
      }
      break;
    case 0x1: case 0x6: each([](int a, int b) { return std::min(a + b, 255); }, flags == 0x6); break;
    case 0x2: case 0x7: each([](int a, int b) { return std::max(a - b, 0); }, flags == 0x7); break;
    case 0x3: case 0x8: each([](int a, int b) { return a && b ? (a * b + 255) >> 8 : 0; }, flags == 0x8); break;
    case 0x4: case 0x9: each([](int a, int b) { return std::min(a, b); }, flags == 0x9); break;
    case 0x5: case 0x10: each([](int a, int b) { return std::max(a, b); }, flags == 0x10); break;
    case 0x11:  // the source is premultiplied; pygame has no limit at 255 where it works without SSE
      if (s.a) each([&](int a, int b) { const int v = a + b - (((a + 1) * s.a) >> 8); return limit ? std::min(v, 255) : v & 255; }, true);
      break;
    default: break;
  }
}

// The part of a blit inside both pictures, as SDL cuts it.
inline bool cut_blit(const SDL_Surface* src, SDL_Rect& from, const SDL_Surface* dst, SDL_Rect& to) {
  int x = from.x, y = from.y, w = from.w, h = from.h;
  if (x < 0) w += x, to.x -= x, x = 0;
  if (y < 0) h += y, to.y -= y, y = 0;
  w = std::min(w, src->w - x), h = std::min(h, src->h - y);
  const SDL_Rect& clip = dst->clip_rect;
  if (const int d = clip.x - to.x; d > 0) w -= d, to.x += d, x += d;
  if (const int d = to.x + w - clip.x - clip.w; d > 0) w -= d;
  if (const int d = clip.y - to.y; d > 0) h -= d, to.y += d, y += d;
  if (const int d = to.y + h - clip.y - clip.h; d > 0) h -= d;
  if (w <= 0 || h <= 0) return to.w = to.h = 0, false;
  from = {x, y, w, h}, to.w = w, to.h = h;
  return true;
}

// combine() for a line of pixels, N bytes at once, with the vectors of GCC and Clang.  Both pictures have
// whole bytes and the alpha, if any, in the highest; with Swap red and blue have changed places.
// `whole` is the alpha of the source surface, `set` and `keep` change the alpha of its pixels.
struct LineOfPixels {
  const Uint8* from;
  Uint8* to;
  int count;
  Uint32 whole, set, keep;
};
template <int Flags, bool DestAlpha, bool Swap, int N>
[[gnu::always_inline]] inline void blend_line(const LineOfPixels& line) {
  using Wide [[gnu::vector_size(N)]] = Uint32;
  using Half [[gnu::vector_size(N)]] = Uint16;
  using Byte [[gnu::vector_size(N)]] = Uint8;
  constexpr Uint32 pair = 0xff00ff, rest = 0xffffff;
  const Uint8* from = line.from;
  Uint8* to = line.to;
  for (int count = line.count; count > 0; count -= N / 4, from += N, to += N) {
    Wide v{}, old{};
    if (count >= N / 4) {
      std::memcpy(&v, from, N), std::memcpy(&old, to, N);
    } else {
      for (int i = 0; i < count; ++i) std::memcpy(reinterpret_cast<Uint8*>(&v) + i * 4, from + i * 4, 4), std::memcpy(reinterpret_cast<Uint8*>(&old) + i * 4, to + i * 4, 4);
    }
    if constexpr (Swap) v = (v & 0xff00ff00) | (v >> 16 & 255) | (v & 255) << 16;
    Wide out;
    if constexpr (Flags == 0) {
      Wide alpha = v >> 24;
      if (line.whole != 255) {
        const Half x = reinterpret_cast<Half>(alpha) * static_cast<Uint16>(line.whole);
        alpha = reinterpret_cast<Wide>((x + 1 + (x >> 8)) >> 8);  // x / 255
      }
      const Half a = reinterpret_cast<Half>(alpha | alpha << 16), less = 256 - a, more = a + 1;
      const Half two = (reinterpret_cast<Half>(old & pair) * less + reinterpret_cast<Half>(v & pair) * more) >> 8;
      const Half one = reinterpret_cast<Half>(old >> 8 & pair) * less + reinterpret_cast<Half>(v >> 8 & pair) * more;
      out = reinterpret_cast<Wide>(two) | (reinterpret_cast<Wide>(one) & 0xff00);
      if constexpr (DestAlpha) {
        const Wide b = old >> 24, clear = reinterpret_cast<Wide>(b == 0);
        const Half x = reinterpret_cast<Half>(alpha) * reinterpret_cast<Half>(b);
        const Wide both = reinterpret_cast<Wide>((x + 1 + (x >> 8)) >> 8);
        out = (clear & ((v & rest) | alpha << 24)) | (~clear & (out | (alpha + b - both) << 24));
      }
    } else {
      v = (v & line.keep) | line.set;
      const Byte a = reinterpret_cast<Byte>(old), b = reinterpret_cast<Byte>(v);
      const Half a0 = reinterpret_cast<Half>(old & pair), a1 = reinterpret_cast<Half>(old >> 8 & pair);
      const Half b0 = reinterpret_cast<Half>(v & pair), b1 = reinterpret_cast<Half>(v >> 8 & pair);
      if constexpr (Flags == 0x1 || Flags == 0x6) {
        const Byte sum = a + b;
        out = reinterpret_cast<Wide>(sum | reinterpret_cast<Byte>(sum < a));
      } else if constexpr (Flags == 0x2 || Flags == 0x7) {
        out = reinterpret_cast<Wide>((a - b) & reinterpret_cast<Byte>(a >= b));
      } else if constexpr (Flags == 0x3 || Flags == 0x8) {
        out = reinterpret_cast<Wide>((a0 * b0 + 255) >> 8) | (reinterpret_cast<Wide>(a1 * b1 + 255) & 0xff00ff00);
      } else if constexpr (Flags == 0x4 || Flags == 0x9) {
        out = reinterpret_cast<Wide>(a < b ? a : b);
      } else if constexpr (Flags == 0x5 || Flags == 0x10) {
        out = reinterpret_cast<Wide>(a > b ? a : b);
      } else {  // 0x11, and nothing changes where the source is clear
        const Wide alpha = v >> 24, clear = reinterpret_cast<Wide>(alpha == 0);
        const Half by = reinterpret_cast<Half>(alpha | alpha << 16);
        Half x0 = a0 + b0 - (((a0 + 1) * by) >> 8), x1 = a1 + b1 - (((a1 + 1) * by) >> 8);
        if constexpr (!Swap) x0 |= reinterpret_cast<Half>(x0 > 255), x1 |= reinterpret_cast<Half>(x1 > 255);  // as pygame does
        out = (clear & old) | (~clear & ((reinterpret_cast<Wide>(x0) & pair) | (reinterpret_cast<Wide>(x1) & pair) << 8));
      }
      if constexpr (!DestAlpha) out &= rest;
      else if constexpr (Flags <= 0x5) out = (out & rest) | (old & ~rest);
    }
    if (count >= N / 4) {
      std::memcpy(to, &out, N);
    } else {
      for (int i = 0; i < count; ++i) std::memcpy(to + i * 4, reinterpret_cast<Uint8*>(&out) + i * 4, 4);
    }
  }
}
template <int Flags, bool DestAlpha, bool Swap>
void blend_rows(LineOfPixels line, int rows, int from_pitch, int to_pitch) {
  for (; rows > 0; --rows, line.from += from_pitch, line.to += to_pitch) blend_line<Flags, DestAlpha, Swap, 16>(line);
}
#if defined(__x86_64__)
template <int Flags, bool DestAlpha, bool Swap>
[[gnu::target("avx2")]] void blend_rows_avx2(LineOfPixels line, int rows, int from_pitch, int to_pitch) {
  for (; rows > 0; --rows, line.from += from_pitch, line.to += to_pitch) blend_line<Flags, DestAlpha, Swap, 32>(line);
}
#endif
template <int Flags>
void blend_rows(bool dest_alpha, bool swap, const LineOfPixels& line, int rows, int from_pitch, int to_pitch) {
  const auto run = [&](auto alpha, auto swapped) {
#if defined(__x86_64__)
    static const bool avx2 = __builtin_cpu_supports("avx2");
    if (avx2 && line.count >= 8) return blend_rows_avx2<Flags, alpha, swapped>(line, rows, from_pitch, to_pitch);
#endif
    blend_rows<Flags, alpha, swapped>(line, rows, from_pitch, to_pitch);
  };
  using Yes = std::true_type;
  using No = std::false_type;
  if (dest_alpha) swap ? run(Yes(), Yes()) : run(Yes(), No());
  else swap ? run(No(), Yes()) : run(No(), No());
}

// False if there are no such flags.
inline bool blend_flagged(int flags, bool dest_alpha, bool swap, const LineOfPixels& line, int rows, int from_pitch, int to_pitch) {
  switch (flags) {
#define PYRT_BLEND(n) case n: return blend_rows<n>(dest_alpha, swap, line, rows, from_pitch, to_pitch), true;
    PYRT_BLEND(0) PYRT_BLEND(0x1) PYRT_BLEND(0x2) PYRT_BLEND(0x3) PYRT_BLEND(0x4) PYRT_BLEND(0x5) PYRT_BLEND(0x6)
    PYRT_BLEND(0x7) PYRT_BLEND(0x8) PYRT_BLEND(0x9) PYRT_BLEND(0x10) PYRT_BLEND(0x11)
#undef PYRT_BLEND
    default: return false;
  }
}

// 0xAARRGGBB or 0xAABBGGRR, or the same without alpha.
inline bool alpha_on_top(const SDL_PixelFormat* f) {
  return WholeBytes::of(f) && f->Gmask == 0xff00 && (f->Rmask | f->Bmask) == 0xff00ff && (f->Amask == 0 || f->Amask == 0xff000000);
}

inline void blend(SDL_Surface* src, SDL_Rect from, SDL_Surface* dst, SDL_Rect& to, int flags) {
  if (!cut_blit(src, from, dst, to)) return;
  const Pixels lock_from(src), lock_to(dst);
  const bool source_alpha = has_alpha(src) && blend_mode(src) != SDL_BLENDMODE_NONE, dest_alpha = has_alpha(dst);
  const int whole = surface_alpha(src), from_size = src->format->BytesPerPixel;
  const bool solid = blend_mode(src) == SDL_BLENDMODE_NONE, wide = from_size == 4 && dst->format->BytesPerPixel == 4;
  Uint32 key = 0;
  const bool keyed = SDL_GetColorKey(src, &key) == 0;
  // Bottom up and from the right when a picture is moved down inside itself.
  const bool back = src->pixels == dst->pixels && (from.y < to.y || (from.y == to.y && from.x < to.x));
  // Without flags a pixel with the colour key is left out; with flags the key means nothing.
  if (!back && !(keyed && flags == 0) && alpha_on_top(src->format) && alpha_on_top(dst->format) && (source_alpha || (flags != 0 && flags != 0x11))) {
    const bool swap = src->format->Rmask != dst->format->Rmask;
    const Uint32 set = source_alpha || !solid ? 0 : 0xff000000, keep = source_alpha ? 0xffffffff : 0xffffff;
    const LineOfPixels line{row(src, from.y) + from.x * 4, row(dst, to.y) + to.x * 4, to.w, static_cast<Uint32>(whole), set, keep};
    if (blend_flagged(flags, dest_alpha, swap, line, to.h, src->pitch, dst->pitch)) return;
  }
  for (int n = 0; n < to.h; ++n) {
    const int j = back ? to.h - 1 - n : n;
    for (int m = 0; m < to.w; ++m) {
      const int i = back ? to.w - 1 - m : m;
      const Uint32 v = pixel(src, from.x + i, from.y + j);
      SDL_Color s, d = color_at(dst, to.x + i, to.y + j);
      SDL_GetRGBA(v, src->format, &s.r, &s.g, &s.b, &s.a);
      if (flags == 0) {
        s.a = source_alpha ? Uint8(s.a * whole / 255) : Uint8(whole);
        if (keyed && v == key) s.a = 0;
      } else if (!source_alpha) {
        s.a = solid || from_size < 4 ? 255 : 0;
        if (flags == 0x11 && solid && from_size > 2) {  // the alpha of the target stays
          d.r = s.r, d.g = s.g, d.b = s.b;
          set_pixel(dst, to.x + i, to.y + j, mapped(dst, d));
          continue;
        }
      }
      combine(d, s, flags, dest_alpha, wide);
      set_pixel(dst, to.x + i, to.y + j, mapped(dst, d));
    }
  }
}

// ---- Copies of 32-bit pictures ----
// SDL's own copies are slow for small pictures in the same way as its fills, see fill_box().
// The same as SDL for pictures without alpha: with a colour key, or with an alpha for the whole picture.
template <bool Key, int N>
[[gnu::always_inline]] inline void copy_line(const Uint8* from, Uint8* to, int count, Uint32 by) {
  using Wide [[gnu::vector_size(N)]] = Uint32;
  using Half [[gnu::vector_size(N)]] = Uint16;
  constexpr Uint32 pair = 0xff00ff;
  for (; count > 0; count -= N / 4, from += N, to += N) {
    Wide v{}, old{};
    const int n = std::min(count, N / 4);
    if (n == N / 4) std::memcpy(&v, from, N), std::memcpy(&old, to, N);
    else for (int i = 0; i < n; ++i) std::memcpy(reinterpret_cast<Uint8*>(&v) + i * 4, from + i * 4, 4), std::memcpy(reinterpret_cast<Uint8*>(&old) + i * 4, to + i * 4, 4);
    Wide out;
    if constexpr (Key) {
      const Wide left_out = reinterpret_cast<Wide>((v & 0xffffff) == by);
      out = (left_out & old) | (~left_out & v & 0xffffff);
    } else {
      const Half a0 = reinterpret_cast<Half>(old & pair), a1 = reinterpret_cast<Half>(old >> 8 & pair);
      const Half x0 = ((reinterpret_cast<Half>(v & pair) - a0) * static_cast<Uint16>(by) >> 8) + a0;
      const Half x1 = ((reinterpret_cast<Half>(v >> 8 & pair) - a1) * static_cast<Uint16>(by) >> 8) + a1;
      out = (reinterpret_cast<Wide>(x0) & pair) | (reinterpret_cast<Wide>(x1) & 0xff) << 8 | (old & 0xff000000);
    }
    if (n == N / 4) std::memcpy(to, &out, N);
    else for (int i = 0; i < n; ++i) std::memcpy(to + i * 4, reinterpret_cast<Uint8*>(&out) + i * 4, 4);
  }
}
#if defined(__x86_64__)
template <bool Key>
[[gnu::target("avx2")]] void copy_rows_avx2(const Uint8* from, int from_pitch, Uint8* to, int to_pitch, int w, int h, Uint32 by) {
  for (; h > 0; --h, from += from_pitch, to += to_pitch) copy_line<Key, 32>(from, to, w, by);
}
#endif
template <bool Key>
void copy_rows(const Uint8* from, int from_pitch, Uint8* to, int to_pitch, int w, int h, Uint32 by) {
#if defined(__x86_64__)
  static const bool avx2 = __builtin_cpu_supports("avx2");
  if (avx2 && w >= 8) return copy_rows_avx2<Key>(from, from_pitch, to, to_pitch, w, h, by);
#endif
  for (; h > 0; --h, from += from_pitch, to += to_pitch) copy_line<Key, 16>(from, to, w, by);
}
// False: SDL has to do it.
inline bool quick_blit(SDL_Surface* src, SDL_Rect from, SDL_Surface* dst, SDL_Rect& place) {
  const SDL_PixelFormat &f = *src->format, &g = *dst->format;
  if (f.BytesPerPixel != 4 || f.format != g.format || f.format == SDL_PIXELFORMAT_UNKNOWN || SDL_HasSurfaceRLE(src) || SDL_MUSTLOCK(dst)) return false;
  Uint32 key = 0;
  const bool keyed = SDL_GetColorKey(src, &key) == 0, solid = blend_mode(src) == SDL_BLENDMODE_NONE;
  const Uint8 alpha = surface_alpha(src);
  const bool plain = f.format == SDL_PIXELFORMAT_RGB888;
  SDL_Rect to = place;
  const auto cut = [&] { return cut_blit(src, from, dst, to) && (place = to, true); };  // if nothing is left, SDL says where
  const auto at = [&] { return row(src, from.y) + from.x * 4; };
  const auto target = [&] { return row(dst, to.y) + to.x * 4; };
  if (solid && alpha == 255 && !keyed) {
    if (!cut()) return false;
    for (int y = 0; y < to.h; ++y) std::memmove(target() + static_cast<std::ptrdiff_t>(y) * dst->pitch, at() + static_cast<std::ptrdiff_t>(y) * src->pitch, static_cast<std::size_t>(to.w) * 4);
    return true;
  }
  if (plain && solid && alpha == 255) {
    if (!cut()) return false;
    copy_rows<true>(at(), src->pitch, target(), dst->pitch, to.w, to.h, key & 0xffffff);
    return true;
  }
#if defined(__x86_64__)  // elsewhere SDL rounds in another way
  if (plain && !solid && !keyed && alpha != 255 && alpha != 128 && blend_mode(src) == SDL_BLENDMODE_BLEND) {
    if (!cut()) return false;
    copy_rows<false>(at(), src->pitch, target(), dst->pitch, to.w, to.h, alpha);
    return true;
  }
#endif
  return false;
}

inline void blit(SDL_Surface* src, SDL_Rect from, SDL_Surface* dst, SDL_Rect& to, int flags) {
  if (flags == 0 && dst->pixels == src->pixels) {
    SDL_Rect f = from, t = to;
    if (cut_blit(src, f, dst, t) && SDL_HasIntersection(&f, &t)) return blend(src, from, dst, to, 0);
  }
  if (flags != 0 && flags != 0x12) return blend(src, from, dst, to, flags);
  Uint32 key;
  if (dst->format->BytesPerPixel == 1 && (has_alpha(src) || surface_alpha(src) != 255)) {  // SDL cannot do it
    if (src->format->BytesPerPixel == 1) return blend(src, from, dst, to, 0);
    SDL_PixelFormat without = *src->format;
    without.palette = nullptr, without.Amask = 0, without.Aloss = without.Ashift = 0;
    without.format = SDL_MasksToPixelFormatEnum(without.BitsPerPixel, without.Rmask, without.Gmask, without.Bmask, 0);
    SDL_Surface* opaque = SDL_ConvertSurface(src, &without, 0);
    if (!opaque) fail_sdl();
    const int bad = SDL_BlitSurface(opaque, &from, dst, &to);
    SDL_FreeSurface(opaque);
    if (bad) fail_sdl();
    return;
  }
  if (flags == 0 && has_alpha(src) && blend_mode(src) != SDL_BLENDMODE_NONE && SDL_GetColorKey(src, &key) != 0 &&
      (dst->format->BytesPerPixel == 4 || dst->format->BytesPerPixel == 2) && !SDL_HasSurfaceRLE(src) && !SDL_HasSurfaceRLE(dst))
    return blend(src, from, dst, to, 0);
  if (quick_blit(src, from, dst, to)) return;
  if (SDL_BlitSurface(src, &from, dst, &to) < 0) fail_sdl();
}

// The pixel format of pictures made with the given number of bits.
inline SDL_PixelFormatEnum format_of(int depth, bool alpha) {
  if (alpha) return depth == 16 ? SDL_PIXELFORMAT_ARGB4444 : depth == 32 ? SDL_PIXELFORMAT_ARGB8888 : SDL_PIXELFORMAT_UNKNOWN;
  switch (depth) {
    case 8: return SDL_PIXELFORMAT_INDEX8;
    case 12: return SDL_PIXELFORMAT_RGB444;
    case 15: return SDL_PIXELFORMAT_RGB555;
    case 16: return SDL_PIXELFORMAT_RGB565;
    case 24: return SDL_BYTEORDER == SDL_LIL_ENDIAN ? SDL_PIXELFORMAT_BGR24 : SDL_PIXELFORMAT_RGB24;
    case 32: return SDL_PIXELFORMAT_RGB888;
    default: return SDL_PIXELFORMAT_UNKNOWN;
  }
}

inline SDL_Window*& window() {
  static SDL_Window* w = nullptr;
  return w;
}
inline Ref<Surface>& screen();
}  // namespace core

// ---- Surface -----------------------------------------------------------------------------
class Surface final : public core::Base {
 public:
  SDL_Surface* s = nullptr;
  Ref<Surface> parent;  // of a subsurface, which starts at (at_x, at_y) in it
  int at_x = 0, at_y = 0;
  bool owned = true;    // not the picture of the window
  std::string memory;   // the pixels of image.frombuffer()

  explicit Surface(SDL_Surface* from, bool own = true) : s(from), owned(own) {
    if (!s && own) core::fail_sdl();
  }
  template <class S, class D = Int, class M = NoneType>
  explicit Surface(const S& size, const Int& flags = 0, const D& depth = D(), const M& masks = M()) {
    core::Cell c;
    if (!core::read_cell(size, c)) throw_error<ValueError>("size needs to be (number width, number height)");
    if (c.x < 0 || c.y < 0) core::fail("Invalid resolution for Surface");
    const bool alpha = (flags.to_i64() & SRCALPHA.to_i64()) != 0;
    const Any how(depth), given(masks);
    Uint32 r, g, b, a;
    int bits;
    if (const auto* like = core::as<Surface>(how)) {
      const SDL_PixelFormat* f = like->get()->format;
      bits = f->BitsPerPixel, r = f->Rmask, g = f->Gmask, b = f->Bmask, a = f->Amask;
      if (alpha && !a) SDL_PixelFormatEnumToMasks(core::format_of(bits == 16 ? 16 : 32, true), &bits, &r, &g, &b, &a);
    } else {
      int depth_bits = 0;
      if (!core::any_int(how, depth_bits)) throw_type_error("'" + type_name_std(how) + "' object cannot be interpreted as an integer");
      if (!depth_bits) depth_bits = 32;
      if (alpha && depth_bits != 16 && depth_bits != 32) throw_error<ValueError>("no standard masks exist for given bitdepth with alpha");
      const auto format = core::format_of(depth_bits, alpha);
      if (format == SDL_PIXELFORMAT_UNKNOWN) throw_error<ValueError>("nonstandard bit depth given");
      SDL_PixelFormatEnumToMasks(format, &bits, &r, &g, &b, &a);
    }
    if (!given.is_none()) {
      if (!core::is_sequence(given) || core::length(given) != 4) throw_error<ValueError>("masks argument must be sequence of four numbers");
      int m[4];
      for (int i = 0; i < 4; ++i)
        if (!core::any_int(core::item(given, i), m[i])) throw_error<ValueError>("invalid mask values in masks sequence");
      r = Uint32(m[0]), g = Uint32(m[1]), b = Uint32(m[2]), a = Uint32(m[3]);
    }
    s = SDL_CreateRGBSurface(0, c.x, c.y, bits, r, g, b, a);
    if (!s) core::fail_sdl();
    if (!a) SDL_SetSurfaceBlendMode(s, SDL_BLENDMODE_NONE);
    if (bits == 8) standard_palette();
  }
  static Ref<Surface> of(SDL_Surface* from) { return Ref<Surface>(new Surface(from)); }
  ~Surface() override { release(); }
  void release() {
    if (s && owned) SDL_FreeSurface(s);
    s = nullptr;
  }
  SDL_Surface* get() const {
    if (!s) core::fail("display Surface quit");
    return s;
  }
  Surface* owner() { return parent ? parent->owner() : this; }

  // ---- What it is ------------------------------------------------------------------------
  Tuple<Int, Int> get_size() const { return core::pair(get()->w, get()->h); }
  Int get_width() const { return Int(get()->w); }
  Int get_height() const { return Int(get()->h); }
  Int get_bitsize() const { return Int(get()->format->BitsPerPixel); }
  Int get_bytesize() const { return Int(get()->format->BytesPerPixel); }
  Int get_pitch() const { return Int(get()->pitch); }
  using Four = Tuple<Int, Int, Int, Int>;
  Four get_masks() const { const auto* f = get()->format; return {Int(f->Rmask), Int(f->Gmask), Int(f->Bmask), Int(f->Amask)}; }
  Four get_shifts() const { const auto* f = get()->format; return {Int(f->Rshift), Int(f->Gshift), Int(f->Bshift), Int(f->Ashift)}; }
  Four get_losses() const { const auto* f = get()->format; return {Int(f->Rloss), Int(f->Gloss), Int(f->Bloss), Int(f->Aloss)}; }
  Int get_flags() const;
  Ref<Rect> get_rect(const Dict<Str, Any>& named = Dict<Str, Any>::make()) const {
    auto r = Rect::of({0, 0, get()->w, get()->h});
    for (const auto& [name, value] : named.items()) r->py_setattr(name.view(), value);
    return r;
  }
  Ref<Rect> get_bounding_rect(const Int& min_alpha = 1) const {
    const core::Pixels lock(get());
    const int least = core::narrow(min_alpha);
    Uint32 key;
    const bool keyed = SDL_GetColorKey(s, &key) == 0;
    int x0 = s->w, y0 = s->h, x1 = -1, y1 = -1;
    for (int y = 0; y < s->h; ++y)
      for (int x = 0; x < s->w; ++x) {
        const Uint32 v = core::pixel(s, x, y);
        Uint8 r, g, b, a;
        SDL_GetRGBA(v, s->format, &r, &g, &b, &a);
        if (a < least || (keyed && v == key)) continue;
        x0 = std::min(x0, x), x1 = std::max(x1, x), y0 = std::min(y0, y), y1 = std::max(y1, y);
      }
    return x1 < 0 ? Rect::of({0, 0, 0, 0}) : Rect::of({x0, y0, x1 - x0 + 1, y1 - y0 + 1});
  }

  // ---- Single pixels ---------------------------------------------------------------------
  template <class P>
  Ref<Color> get_at(const P& pos) const {
    const core::Cell c = place(pos);
    if (c.x < 0 || c.y < 0 || c.x >= get()->w || c.y >= get()->h) throw_error<IndexError>("pixel index out of range");
    const core::Pixels lock(s);
    return Color::of(core::color_at(s, c.x, c.y));
  }
  template <class P>
  Int get_at_mapped(const P& pos) const {
    const core::Cell c = place(pos);
    if (c.x < 0 || c.y < 0 || c.x >= get()->w || c.y >= get()->h) throw_error<IndexError>("pixel index out of range");
    const core::Pixels lock(s);
    return Int(static_cast<std::int32_t>(core::pixel(s, c.x, c.y)));
  }
  template <class P, class C>
  void set_at(const P& pos, const C& color) {
    const core::Cell c = place(pos);
    const SDL_Rect& clip = get()->clip_rect;
    const Uint32 v = core::read_mapped(s, color);
    if (c.x < clip.x || c.y < clip.y || c.x >= clip.x + clip.w || c.y >= clip.y + clip.h) return;
    const core::Pixels lock(s);
    core::set_pixel(s, c.x, c.y, v);
  }
  template <class C>
  Int map_rgb(const C& color) const {
    SDL_Color c;
    if (!core::read_color(color, c)) throw_type_error("invalid color argument");
    return Int(static_cast<std::int32_t>(core::mapped(get(), c)));
  }
  Ref<Color> unmap_rgb(const Int& value) const {
    SDL_Color c;
    SDL_GetRGBA(static_cast<Uint32>(value.to_i64()), get()->format, &c.r, &c.g, &c.b, &c.a);
    return Color::of(c);
  }

  // ---- Fill and blit ---------------------------------------------------------------------
  template <class C, class R = NoneType>
  Ref<Rect> fill(const C& color, const R& rect = R(), const Int& special_flags = 0) {
    const Uint32 v = core::read_mapped(get(), color);
    SDL_Rect r{0, 0, s->w, s->h};
    if (!is_none(rect) && !core::read_rect(rect, r)) throw_error<ValueError>("invalid rectstyle object");
    if (r.w < 0 || r.h < 0 || r.x > s->w || r.y > s->h) return Rect::of({0, 0, 0, 0});
    if (r.x + r.w <= 0 || r.y + r.h <= 0) r.w = r.h = 0;
    r.x = std::max(r.x, 0), r.y = std::max(r.y, 0);  // and w and h stay, as in pygame
    r.w = std::min(r.w, s->w - r.x), r.h = std::min(r.h, s->h - r.y);
    if (r.w <= 0 || r.h <= 0) return Rect::of(r);
    const int flags = core::narrow(special_flags);
    if (flags) {
      SDL_Rect inside;
      SDL_IntersectRect(&r, &s->clip_rect, &inside);
      const core::Pixels lock(s);
      SDL_Color c;
      SDL_GetRGBA(v, s->format, &c.r, &c.g, &c.b, &c.a);
      if (flags < 0 || flags > 0x10 || (flags > 0x9 && flags < 0x10)) core::fail("invalid blend flag for this operation");
      if (core::alpha_on_top(s->format) && inside.w > 0) {  // the same colour again and again is the source
        const std::vector<Uint32> same(static_cast<std::size_t>(inside.w), SDL_MapRGBA(s->format, c.r, c.g, c.b, c.a));
        const Uint32 alpha = s->format->Amask ? 0 : 0xff000000;
        core::blend_flagged(flags, core::has_alpha(s), false, {reinterpret_cast<const Uint8*>(same.data()), core::row(s, inside.y) + inside.x * 4,
                            inside.w, 255, alpha, 0xffffffff}, inside.h, 0, s->pitch);
        return Rect::of(inside);
      }
      for (int y = inside.y; y < inside.y + inside.h; ++y)
        for (int x = inside.x; x < inside.x + inside.w; ++x) {
          SDL_Color d = core::color_at(s, x, y);
          core::combine(d, c, flags, core::has_alpha(s));
          core::set_pixel(s, x, y, core::mapped(s, d));
        }
      return Rect::of(inside);
    }
    core::fill_box(s, r, v);
    return Rect::of(r);
  }

  template <class P, class A = NoneType>
  Ref<Rect> blit(const Ref<Surface>& source, const P& dest, const A& area = A(), const Int& special_flags = 0) {
    if (!source) throw_type_error("argument 1 must be pygame.surface.Surface, not None");
    SDL_Surface *src = source->get(), *dst = get();
    SDL_Rect to{}, from{0, 0, src->w, src->h};
    if (core::Cell c; core::read_cell(dest, c)) to = {c.x, c.y, 0, 0};
    else if (!core::read_rect(dest, to)) throw_type_error("invalid destination position for blit");
    if (!is_none(area) && !core::read_rect(area, from)) throw_type_error("Invalid rectstyle argument");
    if (locked() || source->locks_ || (source->parent && source->owner() == owner())) core::fail("Surfaces must not be locked during blit");
    to.w = from.w, to.h = from.h;
    core::blit(src, from, dst, to, core::narrow(special_flags));
    return Rect::of(to);
  }
  template <class S>
  List<Ref<Rect>> blits(const S& sequence, const Any& doreturn = true) {
    auto done = List<Ref<Rect>>::make();
    const char* wrong = "blit_sequence should be iterator of (Surface, dest)";
    if constexpr (requires { cursor(sequence); }) {
      for (const auto& one : sequence) {
        const Any x(one);
        if (!core::is_sequence(x)) throw_error<ValueError>(wrong);
        const auto n = core::length(x);
        if (n < 2 || n > 4) throw_error<ValueError>(wrong);
        const Any src = core::item(x, 0);
        if (!core::as<Surface>(src)) throw_type_error("Source objects must be a Surface");
        const Any area = n > 2 ? core::item(x, 2) : Any(None);
        done.append(blit(cast<Ref<Surface>>(src), core::item(x, 1), area, n > 3 && !core::item(x, 3).is_none() ? cast<Int>(core::item(x, 3)) : Int(0)));
      }
    } else {
      throw_error<ValueError>(wrong);
    }
    return bool_(doreturn) ? done : List<Ref<Rect>>(None);
  }
  void scroll(const Int& dx = 0, const Int& dy = 0) {
    const int x = core::narrow(dx), y = core::narrow(dy);
    const SDL_Rect c = get()->clip_rect;
    if ((!x && !y) || x <= -c.w || x >= c.w || y <= -c.h || y >= c.h) return;
    const core::Pixels lock(s);
    const int size = s->format->BytesPerPixel, w = c.w - std::abs(x), h = c.h - std::abs(y);
    for (int n = 0; n < h; ++n) {
      const int j = y > 0 ? h - 1 - n : n;
      Uint8* line = core::row(s, c.y + j + std::max(-y, 0)) + (c.x + std::max(-x, 0)) * size;
      std::memmove(core::row(s, c.y + j + std::max(y, 0)) + (c.x + std::max(x, 0)) * size, line, static_cast<std::size_t>(w) * size);
    }
  }

  // ---- Copies ----------------------------------------------------------------------------
  Ref<Surface> copy() const {
    SDL_Surface* made = SDL_ConvertSurface(get(), s->format, 0);
    if (!made) core::fail_sdl();
    return of(made);
  }
  static void need_display() {
    if (!SDL_WasInit(SDL_INIT_VIDEO)) core::fail("cannot convert without pygame.display initialized");
  }
  // convert(), convert(surface), convert(depth, flags), convert(masks, flags)
  template <class A = NoneType>
  Ref<Surface> convert(const A& how = A(), const Int& flags = 0) const {
    need_display();
    const Any x(how);
    SDL_PixelFormat* format = nullptr;
    if (x.is_none()) {
      if (!core::window()) core::fail("No video mode has been set");
      format = SDL_AllocFormat(core::format_of(32, false));
    } else if (const auto* like = core::as<Surface>(x)) {
      format = SDL_AllocFormat(like->get()->format->format);
      if (format->palette) SDL_SetPixelFormatPalette(format, like->get()->format->palette);
    } else {
      int bits;
      if (!core::any_int(x, bits)) throw_error<ValueError>("invalid argument specifying new format to convert to");
      const bool alpha = (flags.to_i64() & SRCALPHA.to_i64()) != 0;
      if (alpha && bits != 16 && bits != 32) throw_error<ValueError>("no standard masks exist for given bitdepth with alpha");
      const auto wanted = core::format_of(bits, alpha);
      if (wanted == SDL_PIXELFORMAT_UNKNOWN) throw_error<ValueError>("nonstandard bit depth given");
      format = SDL_AllocFormat(wanted);
      if (bits == 8) {
        if (!s->format->palette) {  // pygame makes everything white
          SDL_FreeFormat(format);
          SDL_Surface* white = SDL_CreateRGBSurface(0, s->w, s->h, 8, 0, 0, 0, 0);
          if (!white) core::fail_sdl();
          return of(white);
        }
        SDL_SetPixelFormatPalette(format, s->format->palette);
      }
    }
    if (!format) core::fail_sdl();
    SDL_Surface* made = SDL_ConvertSurface(get(), format, 0);
    SDL_FreeFormat(format);
    if (!made) core::fail_sdl();
    if (!core::as<Surface>(x)) SDL_SetSurfaceBlendMode(made, SDL_BLENDMODE_NONE);
    Uint32 key;
    if (SDL_GetColorKey(s, &key) == 0) {
      Uint8 r, g, b, a;
      SDL_GetRGBA(key, s->format, &r, &g, &b, &a);
      SDL_SetColorKey(made, SDL_TRUE, SDL_MapRGBA(made->format, r, g, b, a));
    }
    return of(made);
  }
  template <class A = NoneType>
  Ref<Surface> convert_alpha([[maybe_unused]] const A& how = A()) const {
    need_display();
    if (!core::window()) core::fail("No video mode has been set");
    SDL_Surface* made = SDL_ConvertSurfaceFormat(get(), core::format_of(32, true), 0);
    if (!made) core::fail_sdl();
    SDL_SetSurfaceBlendMode(made, SDL_BLENDMODE_BLEND);
    return of(made);
  }
  Ref<Surface> premul_alpha() const {
    if (!core::has_alpha(get())) throw_error<ValueError>("source surface to be alpha pre-multiplied must have alpha channel");
    auto made = copy();
    const core::Pixels lock(made->s), lock_from(s);
    for (int y = 0; y < s->h; ++y)
      for (int x = 0; x < s->w; ++x) {
        SDL_Color c = core::color_at(s, x, y);
        const auto times = [&](Uint8 v) { return Uint8(((v + 1) * c.a) >> 8); };
        core::set_pixel(made->s, x, y, core::mapped(made->s, {times(c.r), times(c.g), times(c.b), c.a}));
      }
    return made;
  }
  template <class A, class B = NoneType, class C = NoneType, class D = NoneType>
  Ref<Surface> subsurface(const A& a, const B& b = B(), const C& c = C(), const D& d = D()) {
    SDL_Rect r = core::rect_from(a, b, c, d, "invalid rectstyle argument");
    if (r.x < 0 || r.y < 0 || r.w < 0 || r.h < 0 || r.x + r.w > get()->w || r.y + r.h > get()->h)
      throw_error<ValueError>("subsurface rectangle outside surface area");
    const auto* f = s->format;
    SDL_Surface* made = SDL_CreateRGBSurfaceFrom(core::row(s, r.y) + r.x * f->BytesPerPixel, r.w, r.h, f->BitsPerPixel, s->pitch, f->Rmask,
                                                 f->Gmask, f->Bmask, f->Amask);
    if (!made) core::fail_sdl();
    if (f->palette) SDL_SetSurfacePalette(made, f->palette);
    Uint32 key;
    if (SDL_GetColorKey(s, &key) == 0) SDL_SetColorKey(made, SDL_TRUE, key);
    SDL_SetSurfaceBlendMode(made, f->Amask ? SDL_BLENDMODE_BLEND : SDL_BLENDMODE_NONE);
    SDL_SetSurfaceAlphaMod(made, core::surface_alpha(s));
    auto out = of(made);
    out->parent = Ref<Surface>(this);
    out->at_x = r.x, out->at_y = r.y;
    return out;
  }
  Ref<Surface> get_parent() const { return parent; }
  Ref<Surface> get_abs_parent() { return Ref<Surface>(owner()); }
  Tuple<Int, Int> get_offset() const { return core::pair(at_x, at_y); }
  Tuple<Int, Int> get_abs_offset() const {
    int x = at_x, y = at_y;
    for (const Surface* p = parent.get(); p; p = p->parent.get()) x += p->at_x, y += p->at_y;
    return core::pair(x, y);
  }

  // ---- Clip, colour key, alpha -----------------------------------------------------------
  template <class R = NoneType>
  void set_clip(const R& rect = R()) {
    SDL_Rect r;
    if (is_none(rect)) return void(SDL_SetClipRect(get(), nullptr));
    if (!core::read_rect(rect, r)) throw_error<ValueError>("invalid rectstyle object");
    SDL_SetClipRect(get(), &r);
  }
  Ref<Rect> get_clip() const { return Rect::of(get()->clip_rect); }
  template <class C = NoneType>
  void set_colorkey(const C& color = C(), const Int& flags = 0) {
    const bool on = !is_none(color);
    Uint32 v = 0;
    if constexpr (!std::same_as<C, NoneType>)
      if (on) v = core::read_mapped(get(), color);
    if (SDL_SetSurfaceRLE(get(), on && (flags.to_i64() & RLEACCEL.to_i64())) < 0 || SDL_SetColorKey(s, on, v) < 0) core::fail_sdl();
  }
  Ref<Color> get_colorkey() const {
    Uint32 key;
    if (SDL_GetColorKey(get(), &key) < 0) return Ref<Color>(None);
    SDL_Color c;
    SDL_GetRGBA(key, s->format, &c.r, &c.g, &c.b, &c.a);
    return Color::of(c);
  }
  void set_alpha(const Any& value = None, const Int& flags = 0) {
    int a = 255;
    SDL_BlendMode mode = SDL_BLENDMODE_NONE;
    if (!value.is_none()) {
      if (!core::any_int(value, a)) throw_type_error("invalid alpha argument");
      a = std::clamp(a, 0, 255);
      mode = SDL_BLENDMODE_BLEND;
    }
    if (get()->format->BytesPerPixel == 1 && a == 255) mode = SDL_BLENDMODE_NONE;
    if (SDL_SetSurfaceBlendMode(s, mode) < 0 || SDL_SetSurfaceRLE(s, (flags.to_i64() & RLEACCEL.to_i64()) != 0) < 0 || SDL_SetSurfaceAlphaMod(s, Uint8(a)) < 0)
      core::fail_sdl();
  }
  Any get_alpha() const {
    if (core::blend_mode(get()) == SDL_BLENDMODE_NONE) return None;
    return Int(core::surface_alpha(s));
  }
  Int get_blendmode() const { return Int(static_cast<int>(core::blend_mode(get()))); }

  // ---- Palette of 8-bit pictures ---------------------------------------------------------
  Any get_palette() const;
  Ref<Color> get_palette_at(const Int& index) const;
  template <class S>
  void set_palette(const S& colors) {
    if (!get()->format->palette) core::fail("Surface colors are not indexed\n");
    std::vector<SDL_Color> all;
    for (const auto& one : colors) {
      SDL_Color c;
      if (!core::read_color(one, c)) throw_error<ValueError>("takes a sequence of integers of RGB");
      c.a = 255;
      all.push_back(c);
    }
    SDL_SetPaletteColors(s->format->palette, all.data(), 0, std::min(static_cast<int>(all.size()), s->format->palette->ncolors));
  }
  template <class C>
  void set_palette_at(const Int& index, const C& color) {
    SDL_Color c;
    if (!core::read_color(color, c)) throw_type_error("invalid color argument");
    if (!get()->format->palette) core::fail("Surface is not palettized\n");
    if (index.to_i64() < 0 || index.to_i64() >= s->format->palette->ncolors) throw_error<IndexError>("index out of bounds");
    SDL_SetPaletteColors(s->format->palette, &c, core::narrow(index), 1);
  }

  // ---- Locks: only what a program can see of them ----------------------------------------
  void lock() { get(), ++locks_; }
  void unlock() { if (locks_ > 0) --locks_; }
  bool get_locked() const { return locked(); }
  bool mustlock() const { return SDL_MUSTLOCK(get()) || parent; }

  Str py_repr() override {
    if (!s) return "<Surface(Dead Display)>";
    return "<Surface(" + std::to_string(s->w) + "x" + std::to_string(s->h) + "x" + std::to_string(s->format->BitsPerPixel) + " SW)>";
  }
  Any py_copy() { return Any(copy()); }
  Any py_call_method(std::string_view name, const Args& args) override;

 private:
  int locks_ = 0;

  bool locked() const { return locks_ > 0; }
  std::string_view shown_type() const override { return "pygame.surface.Surface"; }
  std::string_view names() const override {
    return " blit blits convert convert_alpha copy fill get_abs_offset get_abs_parent get_alpha get_at get_at_mapped get_bitsize get_blendmode "
           "get_bounding_rect get_bytesize get_clip get_colorkey get_flags get_height get_locked get_losses get_masks get_offset get_palette "
           "get_palette_at get_parent get_pitch get_rect get_shifts get_size get_width lock map_rgb mustlock premul_alpha scroll set_alpha "
           "set_at set_clip set_colorkey set_palette set_palette_at subsurface unlock unmap_rgb __copy__ ";
  }
  // Positions of single pixels have to be whole numbers.
  static core::Cell place(const Ref<Vector2>& pos);
  template <class A, class B>
  static core::Cell place(const Tuple<A, B>& pos) {
    if constexpr (std::same_as<A, Int> && std::same_as<B, Int>) return {core::narrow(py::get<0>(pos)), core::narrow(py::get<1>(pos))};
    else return place(Any(pos));
  }
  template <class P>
  static core::Cell place(const P& pos) {
    const Any x(pos);
    if (!core::is_sequence(x)) throw_type_error("argument 1 must be 2-item sequence, not " + type_name_std(x));
    if (core::length(x) != 2) throw_type_error("argument 1 must be sequence of length 2, not " + std::to_string(core::length(x)));
    const auto whole = [&](int i) {
      const Any v = core::item(x, i);
      int n;
      if (v.is_float() || !core::any_int(v, n)) throw_type_error("'" + type_name_std(v) + "' object cannot be interpreted as an integer");
      return n;
    };
    return {whole(0), whole(1)};
  }
  static std::vector<SDL_Color> standard_colors() {
    std::vector<SDL_Color> all;
    static constexpr Uint8 steps[] = {0, 85, 170, 255}, greens[] = {0, 36, 73, 109, 146, 182, 219, 255};
    for (int i = 0; i < 256; ++i) all.push_back({steps[i >> 5 & 3], greens[i >> 2 & 7], steps[i & 3], 255});
    return all;
  }
  void standard_palette() {
    const auto all = standard_colors();
    SDL_SetPaletteColors(s->format->palette, all.data(), 0, 256);
  }
};

namespace core {
inline Ref<Surface>& screen() {  // the picture of the window
  static Ref<Surface> s;
  return s;
}
}  // namespace core

inline Int Surface::get_flags() const {
  Uint32 flags = 0;
  if (this == core::screen().get()) flags |= SDL_GetWindowFlags(core::window()) & (SDL_WINDOW_FULLSCREEN_DESKTOP | SDL_WINDOW_RESIZABLE | SDL_WINDOW_BORDERLESS | SDL_WINDOW_OPENGL);
  Uint32 out = 0;
  if (this == core::screen().get()) {
    out |= 0x01000000;  // PREALLOC, as pygame shows it
    if (flags & SDL_WINDOW_FULLSCREEN_DESKTOP) out |= static_cast<Uint32>(FULLSCREEN.to_i64());
    if (flags & SDL_WINDOW_RESIZABLE) out |= static_cast<Uint32>(RESIZABLE.to_i64());
    if (flags & SDL_WINDOW_OPENGL) out |= 0x2;  // how SDL shows the picture
    if (flags & SDL_WINDOW_BORDERLESS) out |= static_cast<Uint32>(NOFRAME.to_i64());
  }
  if (parent || !memory.empty()) out |= 0x01000000;
  Uint32 key;
  if (core::blend_mode(get()) != SDL_BLENDMODE_NONE) out |= static_cast<Uint32>(SRCALPHA.to_i64());
  if (SDL_GetColorKey(s, &key) == 0) out |= static_cast<Uint32>(SRCCOLORKEY.to_i64());
  if (SDL_HasSurfaceRLE(s)) out |= 0x2000;
  if (s->flags & SDL_RLEACCEL) out |= 0x4000;  // it is encoded now
  return Int(out);
}
inline Any Surface::get_palette() const {
  if (!get()->format->palette) core::fail("Surface has no palette to get\n");
  VTuple<Ref<Color>> all;
  std::vector<Ref<Color>> colors;
  for (int i = 0; i < s->format->palette->ncolors; ++i) colors.push_back(Color::of(s->format->palette->colors[i]));
  auto list = List<Any>::make();
  for (const auto& c : colors) list.append(Any(Tuple<Int, Int, Int, Int>{Int(c->c.r), Int(c->c.g), Int(c->c.b), Int(255)}));
  return Any(VTuple<Any>::make(list));
}
inline Ref<Color> Surface::get_palette_at(const Int& index) const {
  if (!get()->format->palette) core::fail("Surface has no palette to set\n");
  if (index.to_i64() < 0 || index.to_i64() >= s->format->palette->ncolors) throw_error<IndexError>("index out of bounds");
  SDL_Color c = s->format->palette->colors[index.to_i64()];
  c.a = 255;
  return Color::of(c);
}

inline Any Surface::py_call_method(std::string_view name, const Args& args) {
  using core::with_args;
  using A = const BoundArgs&;
#define PYRT_NONE(method) if (name == #method) return with_args(name, args, 0, {}, [&](A) { return method(); });
  PYRT_NONE(get_size) PYRT_NONE(get_width) PYRT_NONE(get_height) PYRT_NONE(get_bitsize) PYRT_NONE(get_bytesize) PYRT_NONE(get_pitch)
  PYRT_NONE(get_masks) PYRT_NONE(get_shifts) PYRT_NONE(get_losses) PYRT_NONE(get_flags) PYRT_NONE(get_parent) PYRT_NONE(get_abs_parent)
  PYRT_NONE(get_offset) PYRT_NONE(get_abs_offset) PYRT_NONE(get_clip) PYRT_NONE(get_colorkey) PYRT_NONE(get_alpha) PYRT_NONE(get_blendmode)
  PYRT_NONE(get_palette) PYRT_NONE(lock) PYRT_NONE(unlock) PYRT_NONE(get_locked) PYRT_NONE(mustlock) PYRT_NONE(copy) PYRT_NONE(premul_alpha)
#undef PYRT_NONE
#define PYRT_ONE(method, arg) if (name == #method) return with_args(name, args, 1, {arg}, [&](A a) { return method(a[0]); });
  PYRT_ONE(get_at, "x_y") PYRT_ONE(get_at_mapped, "x_y") PYRT_ONE(map_rgb, "color") PYRT_ONE(set_palette, "colors")
#undef PYRT_ONE
  if (name == "__copy__") return Any(copy());
  if (name == "get_rect") {
    if (!args.pos.empty()) throw_type_error("get_rect only accepts keyword arguments");
    auto named = Dict<Str, Any>::make();
    for (const auto& [key, value] : args.kw) named.set(Str(key), value);
    return Any(get_rect(named));
  }
  if (name == "get_bounding_rect") return with_args(name, args, 0, {"min_alpha"}, [&](A a) { return get_bounding_rect(a.has(0) ? a.get<Int>(0) : Int(1)); });
  if (name == "set_at") return with_args(name, args, 2, {"x_y", "color"}, [&](A a) { set_at(a[0], a[1]); });
  if (name == "unmap_rgb") return with_args(name, args, 1, {"mapped_int"}, [&](A a) { return unmap_rgb(a.get<Int>(0)); });
  if (name == "get_palette_at") return with_args(name, args, 1, {"index"}, [&](A a) { return get_palette_at(a.get<Int>(0)); });
  if (name == "set_palette_at") return with_args(name, args, 2, {"index", "color"}, [&](A a) { set_palette_at(a.get<Int>(0), a[1]); });
  if (name == "fill")
    return with_args(name, args, 1, {"color", "rect", "special_flags"}, [&](A a) { return fill(a[0], a[1], a.has(2) ? a.get<Int>(2) : Int(0)); });
  if (name == "blit")
    return with_args(name, args, 2, {"source", "dest", "area", "special_flags"}, [&](A a) {
      if (!core::as<Surface>(a[0])) throw_type_error("argument 1 must be pygame.surface.Surface, not " + type_name_std(a[0]));
      return blit(a.get<Ref<Surface>>(0), a[1], a[2], a.has(3) ? a.get<Int>(3) : Int(0));
    });
  if (name == "blits") return with_args(name, args, 1, {"blit_sequence", "doreturn"}, [&](A a) { return blits(a[0], a.has(1) ? a[1] : Any(true)); });
  if (name == "scroll")
    return with_args(name, args, 0, {"dx", "dy"}, [&](A a) { scroll(a.has(0) ? a.get<Int>(0) : Int(0), a.has(1) ? a.get<Int>(1) : Int(0)); });
  if (name == "convert") return with_args(name, args, 0, {"format", "flags"}, [&](A a) { return convert(a[0], a.has(1) ? a.get<Int>(1) : Int(0)); });
  if (name == "convert_alpha") return with_args(name, args, 0, {"surface"}, [&](A a) { return convert_alpha(a[0]); });
  if (name == "subsurface") return with_args(name, args, 1, {"left", "top", "width", "height"}, [&](A a) { return subsurface(a[0], a[1], a[2], a[3]); });
  if (name == "set_clip") return with_args(name, args, 0, {"rect"}, [&](A a) { set_clip(a[0]); });
  if (name == "set_colorkey") return with_args(name, args, 0, {"color", "flags"}, [&](A a) { set_colorkey(a[0], a.has(1) ? a.get<Int>(1) : Int(0)); });
  if (name == "set_alpha") return with_args(name, args, 0, {"value", "flags"}, [&](A a) { set_alpha(a[0], a.has(1) ? a.get<Int>(1) : Int(0)); });
  return Base::py_call_method(name, args);
}

}  // namespace py::pygame
