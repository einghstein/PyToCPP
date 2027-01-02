// pygame.mask: which pixels of a picture are solid, 64 of them in a word.
#pragma once

#include <bit>
#include <map>

#include "mod_pygame_surface.hpp"

namespace py::pygame {

class Mask final : public core::Base {
 public:
  using Word = std::uint64_t;

  template <class S>
  explicit Mask(const S& size, const Any& fill = false) {
    core::Cell c;
    if (!core::read_cell(size, c)) throw_type_error("size must be two numbers");
    if (c.x < 0 || c.y < 0) throw_error<ValueError>("cannot create mask with negative size");
    shape(c.x, c.y);
    if (bool_(fill)) this->fill();
  }
  Mask(int width, int height, int) { shape(width, height); }
  static Ref<Mask> empty(int width, int height) { return Ref<Mask>(new Mask(width, height, 0)); }

  bool at(int x, int y) const { return words_[index(x, y)] >> (x & 63) & 1; }
  void set_word(int x, int y, Word word) { words_[index(x, y)] = word; }  // the 64 bits from x on
  void put(int x, int y, bool on = true) {
    Word& word = words_[index(x, y)];
    const Word bit = Word{1} << (x & 63);
    word = on ? word | bit : word & ~bit;
  }

  Ref<Mask> copy() const {
    auto made = empty(w, h);
    made->words_ = words_;
    return made;
  }
  Tuple<Int, Int> get_size() const { return core::pair(w, h); }
  Ref<Rect> get_rect(const Dict<Str, Any>& named = Dict<Str, Any>::make()) const {
    auto r = Rect::of({0, 0, w, h});
    for (const auto& [name, value] : named.items()) r->py_setattr(name.view(), value);
    return r;
  }
  template <class P>
  Int get_at(const P& pos) const {
    const auto c = inside(pos);
    return Int(at(c.x, c.y) ? 1 : 0);
  }
  template <class P>
  void set_at(const P& pos, const Any& value = 1) {
    const auto c = inside(pos);
    put(c.x, c.y, bool_(value));
  }
  void fill() {
    std::fill(words_.begin(), words_.end(), ~Word{0});
    trim();
  }
  void clear() { std::fill(words_.begin(), words_.end(), Word{0}); }
  void invert() {
    for (Word& word : words_) word = ~word;
    trim();
  }
  Int count() const {
    std::int64_t n = 0;
    for (const Word word : words_) n += std::popcount(word);
    return Int(n);
  }

  // The first pixel solid in both, or None.
  template <class P>
  VTuple<Int> overlap(const Ref<Mask>& other, const P& offset) const {
    const auto by = shift(other, offset);
    core::Cell found;
    if (by.x >= 0 ? !first_common(*this, *other, by.x, by.y, found) : !first_common(*other, *this, -by.x, -by.y, found)) return VTuple<Int>();
    if (by.x < 0) found = {found.x + by.x, found.y + by.y};
    return VTuple<Int>{Int(found.x), Int(found.y)};
  }
  template <class P>
  Int overlap_area(const Ref<Mask>& other, const P& offset) const {
    std::int64_t n = 0;
    together(*other, shift(other, offset), [&](std::size_t i, Word word) { n += std::popcount(words_[i] & word); });
    return Int(n);
  }
  template <class P>
  Ref<Mask> overlap_mask(const Ref<Mask>& other, const P& offset) const {
    auto made = empty(w, h);
    together(*other, shift(other, offset), [&](std::size_t i, Word word) { made->words_[i] = words_[i] & word; });
    return made;
  }
  template <class P>
  void draw(const Ref<Mask>& other, const P& offset) {
    const auto source = other.get() == this ? copy() : other;
    together(*source, shift(other, offset), [&](std::size_t i, Word word) { words_[i] |= word; });
    trim();
  }
  template <class P>
  void erase(const Ref<Mask>& other, const P& offset) {
    const auto source = other.get() == this ? copy() : other;
    together(*source, shift(other, offset), [&](std::size_t i, Word word) { words_[i] &= ~word; });
  }
  template <class S>
  Ref<Mask> scale(const S& scale) const {
    core::Cell c;
    if (!core::read_cell(scale, c)) throw_type_error("scale must be two numbers");
    if (c.x < 0 || c.y < 0) throw_error<ValueError>("cannot scale mask to negative size");
    auto made = empty(c.x, c.y);
    if (w && h)
      for (int y = 0; y < c.y; ++y)
        for (int x = 0; x < c.x; ++x)
          if (at(static_cast<int>(std::int64_t{x} * w / c.x), static_cast<int>(std::int64_t{y} * h / c.y))) made->put(x, y);
    return made;
  }

  Tuple<Int, Int> centroid() const {
    std::int64_t n = 0, sum_x = 0, sum_y = 0;
    each([&](int x, int y) { ++n, sum_x += x, sum_y += y; });
    return n ? Tuple<Int, Int>{Int(sum_x / n), Int(sum_y / n)} : core::pair(0, 0);
  }
  double angle() const {  // of the longest direction, computed with whole numbers
    std::int64_t n = 0, sx = 0, sy = 0, xx = 0, yy = 0, xy = 0;
    each([&](std::int64_t x, std::int64_t y) { ++n, sx += x, sy += y, xx += x * x, yy += y * y, xy += x * y; });
    if (!n) return 0;
    const std::int64_t cx = sx / n, cy = sy / n;
    return -90.0 * std::atan2(static_cast<double>(2 * (xy / n - cx * cy)), static_cast<double>((xx / n - cx * cx) - (yy / n - cy * cy))) / std::numbers::pi;
  }
  // Around the first solid part with the clock, back to the first point.
  List<Tuple<Int, Int>> outline(const Int& every = 1) const {
    static constexpr int kX[] = {0, 1, 1, 1, 0, -1, -1, -1}, kY[] = {-1, -1, 0, 1, 1, 1, 0, -1};
    auto out = List<Tuple<Int, Int>>::make();
    const int step = core::narrow(every);
    const auto solid = [this](int x, int y) {
      return static_cast<unsigned>(x) < static_cast<unsigned>(w) && static_cast<unsigned>(y) < static_cast<unsigned>(h) && at(x, y);
    };
    core::Cell first{-1, -1};
    for (int y = 0; y < h && first.x < 0; ++y)
      for (int x = 0; x < w && first.x < 0; ++x) if (at(x, y)) first = {x, y};
    if (first.x < 0) return out;
    out.append(core::pair(first.x, first.y));
    int left = step;
    const auto add = [&](core::Cell c) { if (--left == 0) left = step, out.append(core::pair(c.x, c.y)); };
    int n = 0;
    while (n < 8 && !solid(first.x + kX[n], first.y + kY[n])) ++n;
    if (n == 8) return out;
    const core::Cell second{first.x + kX[n], first.y + kY[n]};
    add(second);
    for (core::Cell now = second;;) {
      for (n = (n + 6) & 7; !solid(now.x + kX[n], now.y + kY[n]); n = (n + 1) & 7) {}
      const core::Cell next{now.x + kX[n], now.y + kY[n]};
      if (now.x == first.x && now.y == first.y && next.x == second.x && next.y == second.y) return out;
      add(next), now = next;
    }
  }

  // The part around `pos`, or the largest part.
  template <class P = NoneType>
  Ref<Mask> connected_component(const P& pos = P()) const {
    auto made = empty(w, h);
    int wanted = 0;
    core::Cell c;
    if (!is_none(pos)) {
      c = inside(pos);
      if (!at(c.x, c.y)) return made;
    }
    const Parts parts(*this);
    wanted = is_none(pos) ? parts.largest : parts.of[static_cast<std::size_t>(c.y) * static_cast<std::size_t>(w) + static_cast<std::size_t>(c.x)];
    if (wanted) each([&](int x, int y) { if (parts.of[static_cast<std::size_t>(y) * static_cast<std::size_t>(w) + static_cast<std::size_t>(x)] == wanted) made->put(x, y); });
    return made;
  }
  List<Ref<Mask>> connected_components(const Int& minimum = 0) const {
    const Parts parts(*this);
    std::map<int, Ref<Mask>> masks;
    each([&](int x, int y) {
      const int part = parts.of[static_cast<std::size_t>(y) * static_cast<std::size_t>(w) + static_cast<std::size_t>(x)];
      if (parts.size[static_cast<std::size_t>(part)] < minimum.to_i64()) return;
      auto& mask = masks[part];
      if (!mask) mask = empty(w, h);
      mask->put(x, y);
    });
    auto out = List<Ref<Mask>>::make();
    for (const auto& [part, mask] : masks) out.append(mask);
    return out;
  }
  List<Ref<Rect>> get_bounding_rects() const {
    const Parts parts(*this);
    std::map<int, std::array<int, 4>> sides;
    each([&](int x, int y) {
      const int part = parts.of[static_cast<std::size_t>(y) * static_cast<std::size_t>(w) + static_cast<std::size_t>(x)];
      auto& s = sides.try_emplace(part, std::array<int, 4>{x, y, x, y}).first->second;
      s = {std::min(s[0], x), std::min(s[1], y), std::max(s[2], x), std::max(s[3], y)};
    });
    auto out = List<Ref<Rect>>::make();
    for (const auto& [part, s] : sides) out.append(Rect::of({s[0], s[1], s[2] - s[0] + 1, s[3] - s[1] + 1}));
    return out;
  }

  Ref<Surface> to_surface(const Ref<Surface>& surface = Ref<Surface>(), const Ref<Surface>& setsurface = Ref<Surface>(), const Ref<Surface>& unsetsurface = Ref<Surface>(),
                          const Any& setcolor = Str("white"), const Any& unsetcolor = Str("black"), const Any& dest = None) const {
    Ref<Surface> out = surface;
    if (!out) {
      SDL_Surface* made = SDL_CreateRGBSurfaceWithFormat(0, w, h, 32, core::format_of(32, true));
      if (!made) core::fail_sdl();
      out = Surface::of(made);
    }
    core::Cell place;
    SDL_Rect r;
    if (!dest.is_none() && !core::read_cell(dest, place)) {
      if (!core::read_rect(dest, r)) throw_type_error("dest argument is invalid, expected a sequence or rect");
      place = {r.x, r.y};
    }
    SDL_Surface* d = out->get();
    const auto check = [&](const Ref<Surface>& from, const char* name) {
      if (!from) return;
      const auto *a = from->get()->format, *b = d->format;
      if (a->BytesPerPixel != b->BytesPerPixel || a->BitsPerPixel != b->BitsPerPixel || !a->Amask != !b->Amask)
        throw_error<ValueError>(std::string(name) + " needs to have same bytesize/bitsize/alpha format as surface");
    };
    check(setsurface, "setsurface"), check(unsetsurface, "unsetsurface");
    const Uint32 on = setcolor.is_none() ? 0 : core::read_mapped(d, setcolor), off = unsetcolor.is_none() ? 0 : core::read_mapped(d, unsetcolor);
    const core::Pixels lock(d);
    if (d->format->BytesPerPixel == 4 && !setsurface && !unsetsurface) {  // the usual case
      const bool draw_on = !setcolor.is_none(), draw_off = !unsetcolor.is_none();
      const int from = std::max(0, -place.x), to = static_cast<int>(std::min<std::int64_t>(w, std::int64_t{d->w} - place.x));
      for (int y = std::max(0, -place.y); y < h && y + place.y < d->h; ++y) {
        Uint32* const line = reinterpret_cast<Uint32*>(core::row(d, y + place.y));
        if (draw_on && draw_off) for (int x = from; x < to; ++x) line[x + place.x] = at(x, y) ? on : off;
        else if (draw_on || draw_off) for (int x = from; x < to; ++x) if (at(x, y) == draw_on) line[x + place.x] = draw_on ? on : off;
      }
      return out;
    }
    for (int y = std::max(0, -place.y); y < h && y + place.y < d->h; ++y)
      for (int x = std::max(0, -place.x); x < w && x + place.x < d->w; ++x) {
        const bool solid = at(x, y);
        const Surface* from = (solid ? setsurface : unsetsurface).get();
        if (from && x < from->get()->w && y < from->get()->h) core::set_pixel(d, x + place.x, y + place.y, core::pixel(from->get(), x, y));
        else if (!(solid ? setcolor : unsetcolor).is_none()) core::set_pixel(d, x + place.x, y + place.y, solid ? on : off);
      }
    return out;
  }

  int w = 0, h = 0;

  Str py_repr() override { return "<Mask(" + std::to_string(w) + "x" + std::to_string(h) + ")>"; }
  Any py_copy() { return Any(copy()); }
  Any py_call_method(std::string_view name, const Args& args) override;

 private:
  std::size_t line_ = 0;  // words in a row
  std::vector<Word> words_;

  // The parts of a mask that touch, also at the corners.
  struct Parts {
    std::vector<int> of, size{0};
    int largest = 0;
    explicit Parts(const Mask& m) : of(static_cast<std::size_t>(m.w) * static_cast<std::size_t>(m.h)) {
      std::vector<int> parent{0};
      const auto find = [&](int x) {
        while (parent[static_cast<std::size_t>(x)] != x) x = parent[static_cast<std::size_t>(x)] = parent[static_cast<std::size_t>(parent[static_cast<std::size_t>(x)])];
        return x;
      };
      const auto width = static_cast<std::size_t>(m.w);
      m.each([&](int x, int y) {
        const std::size_t i = static_cast<std::size_t>(y) * width + static_cast<std::size_t>(x);
        const int above = y ? of[i - width] : 0, right = y && x + 1 < m.w ? of[i - width + 1] : 0;
        const int left = y && x ? of[i - width - 1] : 0, before = x ? of[i - 1] : 0;
        int label = above ? above : right ? right : left ? left : before;
        if (!above && right && (left || before)) {
          const int a = find(right), b = find(left ? left : before);
          parent[static_cast<std::size_t>(std::max(a, b))] = std::min(a, b);
        }
        if (!label) label = static_cast<int>(parent.size()), parent.push_back(label), size.push_back(0);
        of[i] = label, ++size[static_cast<std::size_t>(label)];
      });
      for (int x = 1; x < static_cast<int>(parent.size()); ++x) {
        const int root = find(x);
        if (root != x) size[static_cast<std::size_t>(root)] += size[static_cast<std::size_t>(x)];
        if (size[static_cast<std::size_t>(root)] > size[static_cast<std::size_t>(largest)]) largest = root;
      }
      for (int& part : of) part = find(part);
    }
  };

  void shape(int width, int height) {
    w = width, h = height, line_ = (static_cast<std::size_t>(width) + 63) / 64;
    words_.assign(line_ * static_cast<std::size_t>(height), 0);
  }
  std::size_t index(int x, int y) const { return static_cast<std::size_t>(y) * line_ + static_cast<std::size_t>(x >> 6); }
  void trim() {  // no pixels right of the edge
    if (!(w & 63) || !line_) return;
    const Word keep = (Word{1} << (w & 63)) - 1;
    for (std::size_t i = line_ - 1; i < words_.size(); i += line_) words_[i] &= keep;
  }
  template <class F>
  void each(F f) const {  // f(x, y) for the solid pixels, line by line
    std::size_t i = 0;
    for (int y = 0; y < h; ++y)
      for (int x = 0; x < w; x += 64)
        for (Word word = words_[i++]; word; word &= word - 1) f(x + std::countr_zero(word), y);
  }
  template <class P>
  core::Cell inside(const P& pos) const {
    core::Cell c;
    if (!core::read_cell(pos, c)) throw_type_error("pos must be two numbers");
    if (c.x < 0 || c.y < 0 || c.x >= w || c.y >= h) throw_error<IndexError>(std::to_string(c.x) + ", " + std::to_string(c.y) + " is out of bounds");
    return c;
  }
  template <class P>
  static core::Cell shift(const Ref<Mask>& other, const P& offset) {
    if (!other) throw_type_error("argument 1 must be pygame.mask.Mask, not None");
    core::Cell c;
    if (!core::read_cell(offset, c)) throw_type_error("offset must be two numbers");
    return c;
  }
  // 64 pixels of a row from x on; x may be outside.
  Word span(std::int64_t x, int y) const {
    const std::int64_t k = x >> 6;
    const int by = static_cast<int>(x & 63);
    const auto word = [&](std::int64_t i) { return i >= 0 && i < static_cast<std::int64_t>(line_) ? words_[static_cast<std::size_t>(y) * line_ + static_cast<std::size_t>(i)] : Word{0}; };
    return by ? word(k) >> by | word(k + 1) << (64 - by) : word(k);
  }
  // f(index of a word here, the pixels of `other` over it)
  template <class F>
  void together(const Mask& other, core::Cell by, F f) const {
    const std::int64_t last = std::min<std::int64_t>(h, std::int64_t{by.y} + other.h);
    for (std::int64_t y = std::max(0, by.y); y < last; ++y)
      for (std::size_t k = 0; k < line_; ++k)
        f(static_cast<std::size_t>(y) * line_ + k, other.span(static_cast<std::int64_t>(k) * 64 - by.x, static_cast<int>(y - by.y)));
  }
  // The order of pygame: columns of 64 pixels, in each from the top, in each row from the left.
  static bool first_common(const Mask& a, const Mask& b, int right, int down, core::Cell& found) {
    const std::int64_t from = std::max(0, down), to = std::min<std::int64_t>(a.h, std::int64_t{down} + b.h);
    const std::size_t base = static_cast<std::size_t>(right) >> 6;
    const int by = right & 63;
    for (std::size_t j = 0; j < b.line_ && base + j < a.line_; ++j)
      for (std::size_t part = 0; part < (by ? 2u : 1u) && base + j + part < a.line_; ++part)
        for (std::int64_t y = from; y < to; ++y) {
          const Word there = b.words_[static_cast<std::size_t>(y - down) * b.line_ + j];
          const Word both = a.words_[static_cast<std::size_t>(y) * a.line_ + base + j + part] & (part ? there >> (64 - by) : there << by);
          if (both) return found = {static_cast<int>((base + j + part) * 64) + std::countr_zero(both), static_cast<int>(y)}, true;
        }
    return false;
  }
  std::string_view shown_type() const override { return "pygame.mask.Mask"; }
  std::string_view names() const override {
    return " copy get_size get_rect get_at set_at fill clear invert count overlap overlap_area overlap_mask draw erase scale centroid angle outline"
           " connected_component connected_components get_bounding_rects to_surface ";
  }
};

inline Any Mask::py_call_method(std::string_view name, const Args& args) {
  using A = const BoundArgs&;
  using core::with_args;
  const auto mask = [](A a) { return a.get<Ref<Mask>>(0); };
  if (name == "copy") return with_args(name, args, 0, {}, [&](A) { return copy(); });
  if (name == "get_size") return with_args(name, args, 0, {}, [&](A) { return get_size(); });
  if (name == "get_rect") {
    if (!args.pos.empty()) throw_type_error("get_rect only accepts keyword arguments");
    auto named = Dict<Str, Any>::make();
    for (const auto& [key, value] : args.kw) named.set(Str(key), value);
    return get_rect(named);
  }
  if (name == "get_at") return with_args(name, args, 1, {"pos"}, [&](A a) { return get_at(a[0]); });
  if (name == "set_at") return with_args(name, args, 1, {"pos", "value"}, [&](A a) { set_at(a[0], a.has(1) ? a[1] : Any(1)); });
  if (name == "fill") return with_args(name, args, 0, {}, [&](A) { fill(); });
  if (name == "clear") return with_args(name, args, 0, {}, [&](A) { clear(); });
  if (name == "invert") return with_args(name, args, 0, {}, [&](A) { invert(); });
  if (name == "count") return with_args(name, args, 0, {}, [&](A) { return count(); });
  if (name == "overlap") return with_args(name, args, 2, {"other", "offset"}, [&](A a) { return overlap(mask(a), a[1]); });
  if (name == "overlap_area") return with_args(name, args, 2, {"other", "offset"}, [&](A a) { return overlap_area(mask(a), a[1]); });
  if (name == "overlap_mask") return with_args(name, args, 2, {"other", "offset"}, [&](A a) { return overlap_mask(mask(a), a[1]); });
  if (name == "draw") return with_args(name, args, 2, {"other", "offset"}, [&](A a) { draw(mask(a), a[1]); });
  if (name == "erase") return with_args(name, args, 2, {"other", "offset"}, [&](A a) { erase(mask(a), a[1]); });
  if (name == "scale") return with_args(name, args, 1, {"scale"}, [&](A a) { return scale(a[0]); });
  if (name == "centroid") return with_args(name, args, 0, {}, [&](A) { return centroid(); });
  if (name == "angle") return with_args(name, args, 0, {}, [&](A) { return angle(); });
  if (name == "outline") return with_args(name, args, 0, {"every"}, [&](A a) { return outline(a.has(0) ? a.get<Int>(0) : Int(1)); });
  if (name == "connected_component") return with_args(name, args, 0, {"pos"}, [&](A a) { return connected_component(a.has(0) ? a[0] : Any(None)); });
  if (name == "connected_components") return with_args(name, args, 0, {"minimum"}, [&](A a) { return connected_components(a.has(0) ? a.get<Int>(0) : Int(0)); });
  if (name == "get_bounding_rects") return with_args(name, args, 0, {}, [&](A) { return get_bounding_rects(); });
  if (name == "to_surface")
    return with_args(name, args, 0, {"surface", "setsurface", "unsetsurface", "setcolor", "unsetcolor", "dest"}, [&](A a) {
      const auto picture = [&](std::size_t i) { return a.has(i) ? a.get<Ref<Surface>>(i) : Ref<Surface>(); };
      return to_surface(picture(0), picture(1), picture(2), a.has(3) ? a[3] : Any(Str("white")), a.has(4) ? a[4] : Any(Str("black")), a.has(5) ? a[5] : Any(None));
    });
  return Base::py_call_method(name, args);
}
}  // namespace py::pygame

namespace py::pygame_mask {
using pygame::Mask;

inline Ref<Mask> from_surface(const Ref<pygame::Surface>& surface, const Int& threshold = 127) {
  SDL_Surface* s = surface->get();
  auto made = Mask::empty(s->w, s->h);
  const int limit = pygame::core::narrow(threshold);
  Uint32 key;
  const bool keyed = SDL_GetColorKey(s, &key) == 0;
  if (!keyed && !s->format->Amask) {
    if (255 > limit) made->fill();
    return made;
  }
  const pygame::core::Pixels lock(s);
  if (!keyed && pygame::core::WholeBytes::of(s->format)) {
    const int shift = s->format->Ashift;
    for (int y = 0; y < s->h; ++y) {
      const Uint8* from = pygame::core::row(s, y);
      for (int x = 0; x < s->w; x += 64) {
        Mask::Word word = 0;
        for (int k = 0, count = std::min(64, s->w - x); k < count; ++k, from += 4) {
          Uint32 v;
          std::memcpy(&v, from, 4);
          word |= Mask::Word{static_cast<int>(v >> shift & 255) > limit} << k;
        }
        made->set_word(x, y, word);
      }
    }
    return made;
  }
  for (int y = 0; y < s->h; ++y)
    for (int x = 0; x < s->w; ++x) {
      const Uint32 v = pygame::core::pixel(s, x, y);
      if (keyed ? v != key : pygame::core::color_at(s, x, y).a > limit) made->put(x, y);
    }
  return made;
}
}  // namespace py::pygame_mask
