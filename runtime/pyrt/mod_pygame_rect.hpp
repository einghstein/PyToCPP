// pygame.Rect and pygame.Color.
#pragma once

#include "mod_pygame_core.hpp"

namespace py::pygame {

// ---- Rectangle arithmetic on SDL_Rect ------------------------------------------------------
namespace core {
inline SDL_Rect clamp(const SDL_Rect& a, const SDL_Rect& b) {
  const auto place = [](int x, int w, int bx, int bw) {
    if (w >= bw) return bx + bw / 2 - w / 2;
    if (x < bx) return bx;
    return x + w > bx + bw ? bx + bw - w : x;
  };
  return {place(a.x, a.w, b.x, b.w), place(a.y, a.h, b.y, b.h), a.w, a.h};
}
// One axis of the common part; false when there is none.
inline bool common(int a, int al, int b, int bl, int& start, int& size) {
  if (a >= b && a < b + bl) start = a;
  else if (b >= a && b < a + al) start = b;
  else return false;
  if (a + al > b && a + al <= b + bl) size = a + al - start;
  else if (b + bl > a && b + bl <= a + al) size = b + bl - start;
  else return false;
  return true;
}
inline SDL_Rect clip(const SDL_Rect& a, const SDL_Rect& b) {
  SDL_Rect r{};
  if (common(a.x, a.w, b.x, b.w, r.x, r.w) && common(a.y, a.h, b.y, b.h, r.y, r.h)) return r;
  return {a.x, a.y, 0, 0};
}
inline SDL_Rect unite(const SDL_Rect& a, const SDL_Rect& b) {
  const int x = std::min(a.x, b.x), y = std::min(a.y, b.y);
  return {x, y, std::max(a.x + a.w, b.x + b.w) - x, std::max(a.y + a.h, b.y + b.h) - y};
}
inline SDL_Rect fit(const SDL_Rect& a, const SDL_Rect& b) {
  const float ratio = std::max(static_cast<float>(a.w) / static_cast<float>(b.w), static_cast<float>(a.h) / static_cast<float>(b.h));
  const int w = cut(static_cast<float>(a.w) / ratio), h = cut(static_cast<float>(a.h) / ratio);
  return {b.x + (b.w - w) / 2, b.y + (b.h - h) / 2, w, h};
}
inline SDL_Rect inflate(const SDL_Rect& a, int x, int y) { return {a.x - x / 2, a.y - y / 2, a.w + x, a.h + y}; }
inline bool covers(const SDL_Rect& a, const SDL_Rect& b) {
  return a.x <= b.x && a.y <= b.y && a.x + a.w >= b.x + b.w && a.y + a.h >= b.y + b.h && a.x + a.w > b.x && a.y + a.h > b.y;
}
inline bool collide(const SDL_Rect& a, const SDL_Rect& b) {
  if (!a.w || !a.h || !b.w || !b.h) return false;
  const auto meet = [](int x, int w, int bx, int bw) {
    return std::min(x, x + w) < std::max(bx, bx + bw) && std::min(bx, bx + bw) < std::max(x, x + w);
  };
  return meet(a.x, a.w, b.x, b.w) && meet(a.y, a.h, b.y, b.h);
}
inline SDL_Rect normalized(SDL_Rect r) {
  if (r.w < 0) r.x += r.w, r.w = -r.w;
  if (r.h < 0) r.y += r.h, r.h = -r.h;
  return r;
}
inline bool same(const SDL_Rect& a, const SDL_Rect& b) { return a.x == b.x && a.y == b.y && a.w == b.w && a.h == b.h; }
}  // namespace core

// for x in rect; r, g, b, a = color; x, y = vector
template <class T, int N>
class NumberCursor {
 public:
  using value_type = std::remove_cvref_t<decltype(std::declval<T&>().number(0))>;
  explicit NumberCursor(T* of) : of_(of) {}
  bool step(value_type& out) { return i_ < N && (out = of_->number(i_++), true); }

 private:
  Ref<T> of_;
  int i_ = 0;
};

// ---- Rect ----------------------------------------------------------------------------------
// The names of one number and of a pair of numbers: how to read them, how to move the rect there.
#define PYRT_RECT_ONE(X)                         \
  X(x, r.x, r.x = v)                             \
  X(y, r.y, r.y = v)                             \
  X(w, r.w, r.w = v)                             \
  X(h, r.h, r.h = v)                             \
  X(width, r.w, r.w = v)                         \
  X(height, r.h, r.h = v)                        \
  X(left, r.x, r.x = v)                          \
  X(top, r.y, r.y = v)                           \
  X(right, r.x + r.w, r.x = v - r.w)             \
  X(bottom, r.y + r.h, r.y = v - r.h)            \
  X(centerx, r.x + (r.w >> 1), r.x = v - (r.w >> 1)) \
  X(centery, r.y + (r.h >> 1), r.y = v - (r.h >> 1))
#define PYRT_RECT_TWO(X)                                              \
  X(topleft, left, top)                                               \
  X(topright, right, top)                                             \
  X(bottomleft, left, bottom)                                         \
  X(bottomright, right, bottom)                                       \
  X(midtop, centerx, top)                                             \
  X(midleft, left, centery)                                           \
  X(midbottom, centerx, bottom)                                       \
  X(midright, right, centery)                                         \
  X(center, centerx, centery)                                         \
  X(size, w, h)

class Rect final : public core::Base {
 public:
  SDL_Rect r{};

  explicit Rect(const SDL_Rect& rect) : r(rect) {}
  template <class A, class B = NoneType, class C = NoneType, class D = NoneType>
  explicit Rect(const A& a, const B& b = B(), const C& c = C(), const D& d = D()) : r(core::rect_from(a, b, c, d)) {}
  static Ref<Rect> of(const SDL_Rect& rect) { return Ref<Rect>(new Rect(rect)); }

  // rect.x, rect.set_x(v): v may be any number.
#define PYRT_PLACE(name, get, set)                              \
  Int name() const { return Int(get); }                         \
  void put_##name(int v) { set; }                               \
  template <class V>                                            \
  void set_##name(const V& value) { put_##name(whole(value)); }
  PYRT_RECT_ONE(PYRT_PLACE)
#undef PYRT_PLACE
#define PYRT_PLACE(name, one, two)                                               \
  Tuple<Int, Int> name() const { return {one(), two()}; }                        \
  template <class V>                                                             \
  void set_##name(const V& value) {                                              \
    core::Point p;                                                               \
    if (!core::read_point(value, p)) throw_type_error("invalid rect assignment"); \
    put_##one(rounded(p.x)), put_##two(rounded(p.y));                            \
  }
  PYRT_RECT_TWO(PYRT_PLACE)
#undef PYRT_PLACE

  Ref<Rect> copy() const { return of(r); }
  template <class A, class B = NoneType>
  Ref<Rect> move(const A& x, const B& y = B()) const {
    const core::Cell c = two(x, y);
    return of({r.x + c.x, r.y + c.y, r.w, r.h});
  }
  template <class A, class B = NoneType>
  void move_ip(const A& x, const B& y = B()) { r = move(x, y)->r; }
  template <class A, class B = NoneType>
  Ref<Rect> inflate(const A& x, const B& y = B()) const {
    const core::Cell c = two(x, y);
    return of(core::inflate(r, c.x, c.y));
  }
  template <class A, class B = NoneType>
  void inflate_ip(const A& x, const B& y = B()) { r = inflate(x, y)->r; }
  template <class A, class B = NoneType>
  Ref<Rect> scale_by(const A& x, const B& y = B()) const {
    core::Point by;
    if (is_none(y) && core::read_float(x, by.x)) by.y = by.x;
    else if (!core::read_points(x, y, by)) throw_type_error("number pair expected");
    by = {std::fabs(by.x), std::fabs(by.y)};
    return of({core::cut(r.x + r.w / 2 - r.w * by.x / 2), core::cut(r.y + r.h / 2 - r.h * by.y / 2), core::cut(r.w * by.x),
               core::cut(r.h * by.y)});
  }
  template <class A, class B = NoneType>
  void scale_by_ip(const A& x, const B& y = B()) { r = scale_by(x, y)->r; }

  // Each takes a rect, a position and a size, or four numbers.
#define PYRT_WITH_RECT(result, name, code)                                                       \
  template <class A, class B = NoneType, class C = NoneType, class D = NoneType>                 \
  result name(const A& a, const B& b = B(), const C& c = C(), const D& d = D()) {                \
    const SDL_Rect o = core::rect_from(a, b, c, d);                                              \
    code;                                                                                        \
  }
  PYRT_WITH_RECT(void, update, r = o)
  PYRT_WITH_RECT(Ref<Rect>, clamp, return of(core::clamp(r, o)))
  PYRT_WITH_RECT(void, clamp_ip, r = core::clamp(r, o))
  PYRT_WITH_RECT(Ref<Rect>, clip, return of(core::clip(r, o)))
  PYRT_WITH_RECT(Ref<Rect>, union_, return of(core::unite(r, o)))
  PYRT_WITH_RECT(void, union_ip, r = core::unite(r, o))
  PYRT_WITH_RECT(Ref<Rect>, fit, return of(core::fit(r, o)))
  PYRT_WITH_RECT(bool, contains_rect, return core::covers(r, o))
  PYRT_WITH_RECT(bool, colliderect, return core::collide(r, o))
#undef PYRT_WITH_RECT
  void normalize() { r = core::normalized(r); }
  template <class A, class B = NoneType>
  bool collidepoint(const A& x, const B& y = B()) const {
    core::Cell c;
    if (!core::read_cells(x, y, c)) throw_type_error("argument must contain two numbers");
    return c.x >= r.x && c.x < r.x + r.w && c.y >= r.y && c.y < r.y + r.h;
  }
  template <class S>
  Ref<Rect> unionall(const S& rects) const {
    SDL_Rect all = r;
    each(rects, [&](const SDL_Rect& o) { return all = core::unite(all, o), true; });
    return of(all);
  }
  template <class S>
  void unionall_ip(const S& rects) { r = unionall(rects)->r; }
  template <class S>
  Int collidelist(const S& rects) const {
    Int i = 0, found = -1;
    each(rects, [&](const SDL_Rect& o) {
      if (core::collide(r, o)) return found = i, false;
      return i += 1, true;
    });
    return found;
  }
  template <class S>
  List<Int> collidelistall(const S& rects) const {
    auto found = List<Int>::make();
    Int i = 0;
    each(rects, [&](const SDL_Rect& o) {
      if (core::collide(r, o)) found.append(i);
      return i += 1, true;
    });
    return found;
  }
  // The first object, or all, whose rect (what key gives for it, or the object itself) collides.
  template <class S, class F = std::identity>
  auto collideobjects(const S& objects, const F& key = F()) const -> optional_t<elem_t<S>> {
    for (const auto& x : objects)
      if (core::collide(r, rect_of(key, x))) return x;
    return None;
  }
  template <class S, class F = std::identity>
  auto collideobjectsall(const S& objects, const F& key = F()) const {
    auto found = List<elem_t<S>>::make();
    for (const auto& x : objects)
      if (core::collide(r, rect_of(key, x))) found.append(x);
    return found;
  }
  template <class K, class V>
  Any collidedict(const Dict<K, V>& rects, bool values = false) const {
    for (const auto& [key, value] : rects.items())
      if (core::collide(r, values ? rect_of(std::identity(), value) : rect_of(std::identity(), key))) return Tuple<K, V>{key, value};
    return None;
  }
  template <class K, class V>
  auto collidedictall(const Dict<K, V>& rects, bool values = false) const {
    auto found = List<Tuple<K, V>>::make();
    for (const auto& [key, value] : rects.items())
      if (core::collide(r, values ? rect_of(std::identity(), value) : rect_of(std::identity(), key))) found.append(Tuple<K, V>{key, value});
    return found;
  }
  // The part of a line inside the rect: ((x1, y1), (x2, y2)) or ().
  template <class A, class B = NoneType, class C = NoneType, class D = NoneType>
  Any clipline(const A& a, const B& b = B(), const C& c = C(), const D& d = D()) const {
    SDL_Rect line = core::rect_from(a, b, c, d, "number pair expected"), box = core::normalized(r);
    if (!box.w || !box.h || !SDL_IntersectRectAndLine(&box, &line.x, &line.y, &line.w, &line.h)) return VTuple<Any>::make();
    return Tuple<Tuple<Int, Int>, Tuple<Int, Int>>{core::pair(line.x, line.y), core::pair(line.w, line.h)};
  }

  bool has(const Any& x) const {  // `x in rect`
    if (core::is_int(x)) {
      const Int i = x.as_int();
      return i == Int(r.x) || i == Int(r.y) || i == Int(r.w) || i == Int(r.h);
    }
    SDL_Rect o;
    if (!core::any_rect(x, o))
      throw_type_error("'in <pygame.Rect>' requires rect style object or int as left operand");
    return core::covers(r, o);
  }
  template <class T>
  bool contains(const T& x) const { return has(Any(x)); }
  int& at(const Int& index) {
    const std::int64_t i = index.to_i64() < 0 ? index.to_i64() + 4 : index.to_i64();
    if (i < 0 || i > 3) throw_error<IndexError>("Invalid rect Index");
    return i == 0 ? r.x : i == 1 ? r.y : i == 2 ? r.w : r.h;
  }
  Int get(const Int& i) { return Int(at(i)); }
  NumberCursor<Rect, 4> py_cursor();
  Int number(int i) const { return Int(i == 0 ? r.x : i == 1 ? r.y : i == 2 ? r.w : r.h); }
  template <class V>
  void set(const Int& i, const V& value) {
    int& place = at(i);
    if (!core::read_int(value, place)) throw_type_error("Must assign numeric values");
  }
  List<Int> items() const { return List<Int>{Int(r.x), Int(r.y), Int(r.w), Int(r.h)}; }

  Str py_repr() override {
    return "<rect(" + std::to_string(r.x) + ", " + std::to_string(r.y) + ", " + std::to_string(r.w) + ", " + std::to_string(r.h) + ")>";
  }
  bool py_bool() override { return r.w != 0 && r.h != 0; }
  Int py_len() override { return 4; }
  Int py_hash() override { unhashable(); }
  bool py_eq(const Any& other) override { return order(other, false, [](int c) { return c == 0; }); }
  bool py_lt(const Any& other) override { return order(other, true, [](int c) { return c < 0; }) || (!known(other) && Object::py_lt(other)); }
  bool py_le(const Any& other) override { return order(other, true, [](int c) { return c <= 0; }) || (!known(other) && Object::py_le(other)); }
  bool py_gt(const Any& other) override { return order(other, true, [](int c) { return c > 0; }) || (!known(other) && Object::py_gt(other)); }
  bool py_ge(const Any& other) override { return order(other, true, [](int c) { return c >= 0; }) || (!known(other) && Object::py_ge(other)); }
  bool py_contains(const Any& x) override { return has(x); }
  Any py_getitem(const Any& key) override {
    if (core::as<Slice>(key)) return Any(items()).getitem(key);
    return get(to_index(key));
  }
  void py_setitem(const Any& key, const Any& value) override { set(to_index(key), value); }
  Iter<Any> py_iter() override { return Any(items()).object()->py_iter(); }
  bool py_is_a(std::string_view abc) override { return abc == "Sequence" || abc == "Collection" || abc == "Iterable" || abc == "Sized"; }
  Ref<Object> py_copy(CopyMemo*) override { return of(r); }
  void py_setattr(std::string_view name, const Any& value) override {
#define PYRT_NAME(name_, a, b) if (name == #name_) return set_##name_(value);
    PYRT_RECT_ONE(PYRT_NAME)
    PYRT_RECT_TWO(PYRT_NAME)
#undef PYRT_NAME
    no_attribute(name, core::kNoDict);
  }
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override {
    using core::with_args;
    using A = const BoundArgs&;
    if (name == "colliderect" && args.pos.size() == 1 && args.kw.empty())  // the most frequent one
      if (const Rect* other = core::as<Rect>(args.pos[0])) return Any(core::collide(r, other->r));
#define PYRT_PAIR(method) \
  if (name == #method) return with_args(name, args, 1, {"x", "y"}, [&](A a) { return method(a[0], a[1]); });
    PYRT_PAIR(move) PYRT_PAIR(move_ip) PYRT_PAIR(inflate) PYRT_PAIR(inflate_ip) PYRT_PAIR(scale_by) PYRT_PAIR(scale_by_ip)
    PYRT_PAIR(collidepoint)
#undef PYRT_PAIR
#define PYRT_FOUR(shown, method) \
  if (name == #shown) return with_args(name, args, 1, {"left", "top", "width", "height"}, [&](A a) { return method(a[0], a[1], a[2], a[3]); });
    PYRT_FOUR(update, update) PYRT_FOUR(clamp, clamp) PYRT_FOUR(clamp_ip, clamp_ip) PYRT_FOUR(clip, clip) PYRT_FOUR(union, union_)
    PYRT_FOUR(union_ip, union_ip) PYRT_FOUR(fit, fit) PYRT_FOUR(contains, contains_rect) PYRT_FOUR(colliderect, colliderect)
    PYRT_FOUR(clipline, clipline)
#undef PYRT_FOUR
    if (name == "copy" || name == "__copy__") return with_args(name, args, 0, {}, [&](A) { return copy(); });
    if (name == "normalize") return with_args(name, args, 0, {}, [&](A) { normalize(); });
    if (name == "unionall") return with_args(name, args, 1, {"rects"}, [&](A a) { return unionall(a[0]); });
    if (name == "unionall_ip") return with_args(name, args, 1, {"rects"}, [&](A a) { unionall_ip(a[0]); });
    if (name == "collidelist") return with_args(name, args, 1, {"rects"}, [&](A a) { return collidelist(a[0]); });
    if (name == "collidelistall") return with_args(name, args, 1, {"rects"}, [&](A a) { return collidelistall(a[0]); });
    if (name == "__len__") return Int(4);
    if (name == "__getitem__" && args.pos.size() == 1) return py_getitem(args.pos[0]);
    return Base::py_call_method(name, args);
  }

 private:
  std::string_view shown_type() const override { return "pygame.rect.Rect"; }
  std::string_view names() const override {
    return " clamp clamp_ip clip clipline collidedict collidedictall collidelist collidelistall collideobjects collideobjectsall "
           "collidepoint colliderect contains copy fit inflate inflate_ip move move_ip normalize scale_by scale_by_ip union union_ip "
           "unionall unionall_ip update __getitem__ __setitem__ __len__ __iter__ __contains__ ";
  }
  bool read(std::string_view name, Any& out) override {
#define PYRT_NAME(name_, a, b) if (name == #name_) return out = name_(), true;
    PYRT_RECT_ONE(PYRT_NAME)
    PYRT_RECT_TWO(PYRT_NAME)
#undef PYRT_NAME
    return false;
  }
  // rect.x = 2.5 rounds, unlike Rect(2.5, ...) and rect.move(2.5, 0).
  static int rounded(double v) { return core::cut(std::round(v)); }
  template <class V>
  static int whole(const V& value) {
    double v;
    if (!core::read_float(value, v)) throw_type_error("invalid rect assignment");
    return rounded(v);
  }
  template <class A, class B>
  static core::Cell two(const A& a, const B& b) {
    core::Cell c;
    if (!core::read_cells(a, b, c)) throw_type_error("argument must contain two numbers");
    return c;
  }
  template <class S, class F>
  static void each(const S& rects, F f) {
    if (!core::is_sequence(Any(rects))) throw_type_error("Argument must be a sequence of rectstyle objects.");
    const auto go = [&](const auto& all) {
      for (const auto& x : all) {
        SDL_Rect o;
        if (!core::read_rect(x, o)) throw_type_error("Argument must be a sequence of rectstyle objects.");
        if (!f(o)) return;
      }
    };
    if constexpr (Iterable<S>) go(rects);
    else go(Any(rects));
  }
  template <class F, class T>
  static SDL_Rect rect_of(const F& key, const T& x) {
    SDL_Rect o;
    if (!core::read_rect(key(x), o)) throw_type_error("Argument must be rect style object");
    return o;
  }
  static bool known(const Any& other) {
    SDL_Rect o;
    return core::any_rect(other, o);
  }
  template <class F>
  bool order(const Any& other, bool, F test) const {
    SDL_Rect o;
    if (!core::any_rect(other, o)) return false;
    const int a[] = {r.x, r.y, r.w, r.h}, b[] = {o.x, o.y, o.w, o.h};
    for (int i = 0; i < 4; ++i)
      if (a[i] != b[i]) return test(a[i] < b[i] ? -1 : 1);
    return test(0);
  }
};

// ---- Color ---------------------------------------------------------------------------------
class Color final : public core::Base {
 public:
  SDL_Color c{0, 0, 0, 255};

  explicit Color(SDL_Color color) : c(color) {}
  template <class A, class B = NoneType, class C = NoneType, class D = NoneType>
  explicit Color(const A& r, const B& g = B(), const C& b = C(), const D& a = D()) { update(r, g, b, a); }
  static Ref<Color> of(SDL_Color color) { return Ref<Color>(new Color(color)); }

  template <class A, class B = NoneType, class C = NoneType, class D = NoneType>
  void update(const A& r, const B& g = B(), const C& b = C(), const D& a = D()) {
    if (is_none(g)) {
      const Any x(r);
      if (core::is_int(x)) {
        const std::int64_t v = x.as_int().to_i64();
        if (v < 0 || v > 0xffffffffLL) core::bad_color();
        c = {Uint8(v >> 24), Uint8(v >> 16), Uint8(v >> 8), Uint8(v)};
      } else if (!core::read_color(r, c)) {
        throw_type_error("invalid color argument");
      }
      return;
    }
    if (is_none(b)) core::bad_color();
    c = {part(r), part(g), part(b), is_none(a) ? c.a : part(a)};  // update(r, g, b) keeps a
  }

#define PYRT_PART(name)                          \
  Int name() const { return Int(c.name); }       \
  template <class V>                             \
  void set_##name(const V& value) { c.name = channel(Any(value)); }
  PYRT_PART(r) PYRT_PART(g) PYRT_PART(b) PYRT_PART(a)
#undef PYRT_PART
  using Three = Tuple<double, double, double>;
  using Four = Tuple<double, double, double, double>;
  Four hsva() const;
  Four hsla() const;
  Three cmy() const { return {1.0 - c.r / 255.0, 1.0 - c.g / 255.0, 1.0 - c.b / 255.0}; }
  Three i1i2i3() const {
    const double r = c.r / 255.0, g = c.g / 255.0, b = c.b / 255.0;
    return {(r + g + b) / 3.0, (r - b) / 2.0, (2 * g - r - b) / 4.0};
  }
  template <class V> void set_hsva(const V& value) { from_hsva(Any(value)); }
  template <class V> void set_hsla(const V& value) { from_hsla(Any(value)); }
  template <class V> void set_cmy(const V& value) { from_cmy(Any(value)); }
  Four normalize() const { return {c.r / 255.0, c.g / 255.0, c.b / 255.0, c.a / 255.0}; }
  Ref<Color> correct_gamma(double gamma) const {
    const auto f = [&](Uint8 v) {
      const double x = std::pow(v / 255.0, gamma);
      return x > 1.0 ? Uint8(255) : x < 0.0 ? Uint8(0) : Uint8(x * 255 + .5);
    };
    return of({f(c.r), f(c.g), f(c.b), f(c.a)});
  }
  template <class V>
  Ref<Color> lerp(const V& other, double amount) const {
    const SDL_Color o = Color(other).c;
    if (amount < 0 || amount > 1) throw_error<ValueError>("Argument 2 must be in range [0, 1]");
    const auto f = [&](Uint8 x, Uint8 y) { return Uint8(std::round(x * (1 - amount) + y * amount)); };
    return of({f(c.r, o.r), f(c.g, o.g), f(c.b, o.b), f(c.a, o.a)});
  }
  Ref<Color> premul_alpha() const {
    const auto f = [&](Uint8 v) { return Uint8(((v + 1) * c.a) >> 8); };
    return of({f(c.r), f(c.g), f(c.b), c.a});
  }
  Ref<Color> grayscale() const {
    const Uint8 v = Uint8(0.299 * c.r + 0.587 * c.g + 0.114 * c.b);
    return of({v, v, v, c.a});
  }
  Ref<Color> copy() const { return of(c); }

  Uint8& at(const Int& index) {
    const std::int64_t i = index.to_i64();  // c[-1] is no colour part in pygame
    if (i < 0 || i > 3) throw_error<IndexError>("invalid index");
    return i == 0 ? c.r : i == 1 ? c.g : i == 2 ? c.b : c.a;
  }
  Int get(const Int& i) { return Int(at(i)); }
  NumberCursor<Color, 4> py_cursor();
  Int number(int i) const { return Int(i == 0 ? c.r : i == 1 ? c.g : i == 2 ? c.b : c.a); }
  template <class V>
  void set(const Int& i, const V& value) { at(i) = channel(Any(value)); }
  VTuple<Int> items() const { return VTuple<Int>{Int(c.r), Int(c.g), Int(c.b), Int(c.a)}; }
  Int to_int() const { return Int((std::int64_t(c.r) << 24) | (c.g << 16) | (c.b << 8) | c.a); }
  Ref<Color> inverted() const { return of({Uint8(255 - c.r), Uint8(255 - c.g), Uint8(255 - c.b), Uint8(255 - c.a)}); }
  Ref<Color> combined(BinOp op, const Color& o) const {
    const auto f = [op](int x, int y) -> Uint8 {
      switch (op) {
        case BinOp::Add: return Uint8(std::min(255, x + y));
        case BinOp::Sub: return Uint8(std::max(0, x - y));
        case BinOp::Mul: return Uint8(std::min(255, x * y));
        case BinOp::FloorDiv: return Uint8(y ? x / y : 0);
        default: return Uint8(y ? x % y : 0);
      }
    };
    return of({f(c.r, o.c.r), f(c.g, o.c.g), f(c.b, o.c.b), f(c.a, o.c.a)});
  }

  Str py_repr() override {
    return "(" + std::to_string(c.r) + ", " + std::to_string(c.g) + ", " + std::to_string(c.b) + ", " + std::to_string(c.a) + ")";
  }
  Int py_len() override { return 4; }
  Int py_int() override { return to_int(); }
  double py_float() override { return to_double(to_int()); }
  bool py_index(Int& out) override { return out = to_int(), true; }
  Int py_hash() override { unhashable(); }
  bool py_eq(const Any& other) override {
    SDL_Color o;
    if (!core::as<Color>(other) && (!core::is_sequence(other) || type_name_std(other) == "list")) return false;
    try {
      if (!core::any_color(other, o)) return false;
    } catch (const Ref<BaseException>&) {
      return false;
    }
    return c.r == o.r && c.g == o.g && c.b == o.b && c.a == o.a;
  }
  Any py_getitem(const Any& key) override {
    if (core::as<Slice>(key)) return Any(items()).getitem(key);
    return get(to_index(key));
  }
  void py_setitem(const Any& key, const Any& value) override { set(to_index(key), value); }
  Iter<Any> py_iter() override { return Any(items()).object()->py_iter(); }
  bool py_contains(const Any& x) override { return Any(items()).contains(x); }
  bool py_is_a(std::string_view abc) override { return abc == "Sequence" || abc == "Collection" || abc == "Iterable" || abc == "Sized"; }
  Ref<Object> py_copy(CopyMemo*) override { return of(c); }
  bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override {
    Color* o = core::as<Color>(other);
    if (!o || (op != BinOp::Add && op != BinOp::Sub && op != BinOp::Mul && op != BinOp::FloorDiv && op != BinOp::Mod)) return false;
    result = Any(reflected ? o->combined(op, *this) : combined(op, *o));
    return true;
  }
  bool py_unary(UnaryOp op, Any& result) override {
    if (op != UnaryOp::Invert) return false;
    return result = Any(inverted()), true;
  }
  void py_setattr(std::string_view name, const Any& value) override {
#define PYRT_NAME(name_) if (name == #name_) return set_##name_(value);
    PYRT_NAME(r) PYRT_NAME(g) PYRT_NAME(b) PYRT_NAME(a) PYRT_NAME(hsva) PYRT_NAME(hsla) PYRT_NAME(cmy)
#undef PYRT_NAME
    no_attribute(name, core::kNoDict);
  }
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override {
    using core::with_args;
    using A = const BoundArgs&;
    if (name == "lerp") return with_args(name, args, 2, {"color", "amount"}, [&](A a) { return lerp(a[0], a.get<double>(1)); });
    if (name == "update") return with_args(name, args, 1, {"r", "g", "b", "a"}, [&](A a) { update(a[0], a[1], a[2], a[3]); });
    if (name == "correct_gamma") return with_args(name, args, 1, {"gamma"}, [&](A a) { return correct_gamma(a.get<double>(0)); });
    if (name == "normalize") return with_args(name, args, 0, {}, [&](A) { return normalize(); });
    if (name == "premul_alpha") return with_args(name, args, 0, {}, [&](A) { return premul_alpha(); });
    if (name == "grayscale") return with_args(name, args, 0, {}, [&](A) { return grayscale(); });
    if (name == "__len__") return Int(4);
    if (name == "__getitem__" && args.pos.size() == 1) return py_getitem(args.pos[0]);
    return Base::py_call_method(name, args);
  }

 private:
  std::string_view shown_type() const override { return "pygame.color.Color"; }
  std::string_view names() const override {
    return " normalize correct_gamma lerp premul_alpha grayscale update __getitem__ __setitem__ __len__ __iter__ __int__ __float__ "
           "__index__ __contains__ __add__ __sub__ __mul__ __floordiv__ __mod__ __invert__ ";
  }
  bool read(std::string_view name, Any& out) override {
#define PYRT_NAME(name_) if (name == #name_) return out = name_(), true;
    PYRT_NAME(r) PYRT_NAME(g) PYRT_NAME(b) PYRT_NAME(a) PYRT_NAME(hsva) PYRT_NAME(hsla) PYRT_NAME(cmy) PYRT_NAME(i1i2i3)
#undef PYRT_NAME
    return false;
  }
  static Uint8 channel(const Any& x) {
    std::int64_t v = -1;
    if (core::is_int(x)) v = x.as_int().to_i64();
    else if (x.is_float()) v = core::cut(x.as_float());
    if (v < 0) core::bad_color();
    if (v > 255) throw_error<ValueError>("color exceeds allowed range");
    return Uint8(v);
  }
  template <class V>
  static Uint8 part(const V& value) {
    const Any x(value);  // Color(1.5, 2, 3) is a mistake, Color((1.5, 2, 3)) is not
    int v;
    if (!core::is_int(x) || !core::any_int(x, v) || v < 0 || v > 255) core::bad_color();
    return Uint8(v);
  }
  static std::vector<double> numbers(const Any& value, std::size_t least, std::size_t most, const char* what);
  void from_hsva(const Any& value);
  void from_hsla(const Any& value);
  void from_cmy(const Any& value);
};

inline NumberCursor<Rect, 4> Rect::py_cursor() { return NumberCursor<Rect, 4>(this); }
inline NumberCursor<Color, 4> Color::py_cursor() { return NumberCursor<Color, 4>(this); }

inline Color::Four Color::hsva() const {
  const double r = c.r / 255.0, g = c.g / 255.0, b = c.b / 255.0;
  const double top = std::max({r, g, b}), low = std::min({r, g, b}), diff = top - low;
  const double v = 100. * top, a = c.a / 255.0 * 100.0;
  if (top == low) return {0.0, 0.0, v, a};
  double h = top == r ? std::fmod(60 * ((g - b) / diff), 360.) : top == g ? 60 * ((b - r) / diff) + 120. : 60 * ((r - g) / diff) + 240.;
  if (h < 0) h += 360.;
  return {h, std::min(100. * (top - low) / top, 100.), v, a};
}
inline Color::Four Color::hsla() const {
  const double r = c.r / 255.0, g = c.g / 255.0, b = c.b / 255.0;
  const double top = std::max({r, g, b}), low = std::min({r, g, b}), diff = top - low;
  const double l = 50. * (top + low), a = c.a / 255.0 * 100.0;
  if (top == low) return {0.0, 0.0, l, a};
  const double s = l <= 50 ? diff / (top + low) : diff / (2 - top - low);
  double h = top == r ? std::fmod(60 * ((g - b) / diff), 360.) : top == g ? 60 * ((b - r) / diff) + 120. : 60 * ((r - g) / diff) + 240.;
  if (h < 0) h += 360.;
  return {h, std::min(s * 100., 100.), l, a};
}
inline std::vector<double> Color::numbers(const Any& value, std::size_t least, std::size_t most, const char* what) {
  std::vector<double> out;
  if (!core::is_sequence(value) || core::length(value) < static_cast<std::int64_t>(least) || core::length(value) > static_cast<std::int64_t>(most))
    throw_error<ValueError>(std::string("invalid ") + what + " value");
  for (std::int64_t i = 0; i < core::length(value); ++i) {
    double d;
    if (!core::any_float(core::item(value, i), d) || d < 0 || d > (what[0] == 'C' ? 1 : i == 0 ? 360 : 100))
      throw_error<ValueError>(std::string("invalid ") + what + " value");
    out.push_back(d);
  }
  return out;
}
inline void Color::from_hsva(const Any& value) {
  const std::vector<double> p = numbers(value, 3, 4, "HSVA");
  const double h = p[0], s = p[1] / 100, v = p[2] / 100, a = p.size() > 3 ? p[3] : 100;
  const int sector = static_cast<int>(std::floor(h / 60.0));
  const double f = h / 60.0 - sector, low = v * (1 - s), down = v * (1 - s * f), up = v * (1 - s * (1 - f));
  const auto put = [&](double r, double g, double b) { c = {Uint8(r * 255), Uint8(g * 255), Uint8(b * 255), c.a}; };
  switch (sector) {
    case 1: put(down, v, low); break;
    case 2: put(low, v, up); break;
    case 3: put(low, down, v); break;
    case 4: put(up, low, v); break;
    case 5: put(v, low, down); break;
    default: put(v, up, low); break;
  }
  c.a = Uint8(a / 100.0 * 255);
}
inline void Color::from_hsla(const Any& value) {
  const std::vector<double> p = numbers(value, 3, 4, "HSLA");
  const double h = p[0], s = p[1] / 100, l = p[2] / 100, a = p.size() > 3 ? p[3] : 100;
  c.a = Uint8(a / 100.0 * 255);
  if (s == 0) {
    c.r = c.g = c.b = Uint8(l * 255);
    return;
  }
  const double q = l < 0.5 ? l * (1 + s) : l + s - l * s, low = 2 * l - q, hue = h / 360;
  const auto f = [&](double t) {
    if (t < 0) t += 1;
    else if (t > 1) t -= 1;
    if (t < 1. / 6.) return Uint8((low + (q - low) * 6 * t) * 255);
    if (t < 0.5) return Uint8(q * 255);
    if (t < 2. / 3.) return Uint8((low + (q - low) * (2. / 3. - t) * 6) * 255);
    return Uint8(low * 255);
  };
  c.r = f(hue + 1. / 3.), c.g = f(hue), c.b = f(hue - 1. / 3.);
}
inline void Color::from_cmy(const Any& value) {
  const std::vector<double> p = numbers(value, 3, 3, "CMY");
  c.r = Uint8((1.0 - p[0]) * 255), c.g = Uint8((1.0 - p[1]) * 255), c.b = Uint8((1.0 - p[2]) * 255);
}

inline Ref<Color> operator+(const Ref<Color>& a, const Ref<Color>& b) { return a->combined(BinOp::Add, *b); }
inline Ref<Color> operator-(const Ref<Color>& a, const Ref<Color>& b) { return a->combined(BinOp::Sub, *b); }
inline Ref<Color> operator*(const Ref<Color>& a, const Ref<Color>& b) { return a->combined(BinOp::Mul, *b); }

// ---- Reading arguments -----------------------------------------------------------------------
namespace core {
inline bool read_rect(const Ref<Rect>& v, SDL_Rect& out) { return v.get() && (out = v->r, true); }

inline bool touching(const Any& a, const Any& b) {  // a.colliderect(b) for sprite.py
  const Rect *left = as<Rect>(a), *right = as<Rect>(b);
  return left && right ? collide(left->r, right->r) : truthy(a.call_method("colliderect", b));
}
inline bool any_rect(const Any& v, SDL_Rect& out) {
  if (const Rect* rect = as<Rect>(v)) return out = rect->r, true;
  if (is_sequence(v)) {
    const std::int64_t n = length(v);
    if (n == 1) return any_rect(item(v, 0), out);
    if (n == 4)
      return any_int(item(v, 0), out.x) && any_int(item(v, 1), out.y) && any_int(item(v, 2), out.w) && any_int(item(v, 3), out.h);
    Cell p, s;
    if (n != 2 || !any_cell(item(v, 0), p) || !any_cell(item(v, 1), s)) return false;
    return out = {p.x, p.y, s.x, s.y}, true;
  }
  if (!v.object() || !v.hasattr("rect")) return false;
  Any rect = v.getattr("rect");
  if (callable(rect)) rect = rect.call();
  return any_rect(rect, out);
}

template <class A, class B, class C>
bool read_color(const Tuple<A, B, C>& v, SDL_Color& out) {
  if constexpr (std::same_as<A, Int> && std::same_as<B, Int> && std::same_as<C, Int>) {
    const Int &r = get<0>(v), &g = get<1>(v), &b = get<2>(v);
    if (r < Int(0) || r > Int(255) || g < Int(0) || g > Int(255) || b < Int(0) || b > Int(255)) bad_color();
    return out = {Uint8(r.to_i64()), Uint8(g.to_i64()), Uint8(b.to_i64()), 255}, true;
  } else return any_color(Any(v), out);
}

inline bool any_color(const Any& v, SDL_Color& out) {
  if (const Color* color = as<Color>(v)) return out = color->c, true;
  if (v.is_str()) return out = named_color(v.as_str().view()), true;
  std::span<const Any> plain;  // of a plain (r, g, b) or (r, g, b, a)
  if (const auto* t = as<VTupleObj<Any>>(v)) plain = {t->items.data(), t->items.size()};
  else if (const auto* l = as<ListObj<Any>>(v)) plain = {l->items.data(), l->items.size()};
  const auto byte = [](const Any& x) { return x.tag() == Any::Tag::Int && x.raw_i64() >= 0 && x.raw_i64() <= 255; };
  if ((plain.size() == 3 || plain.size() == 4) && std::ranges::all_of(plain, byte)) {
    const auto at = [&](std::size_t i) { return Uint8(plain[i].raw_i64()); };
    return out = {at(0), at(1), at(2), plain.size() == 4 ? at(3) : Uint8(255)}, true;
  }
  if (!is_sequence(v)) return false;
  const std::int64_t n = length(v);
  if (n == 1) return any_color(item(v, 0), out);
  if (n < 3 || n > 4) bad_color();
  Uint8 parts[4] = {0, 0, 0, 255};
  for (std::int64_t i = 0; i < n; ++i) {
    int x;
    if (!any_int(item(v, i), x) || x < 0 || x > 255) bad_color();
    parts[i] = Uint8(x);
  }
  return out = {parts[0], parts[1], parts[2], parts[3]}, true;
}

inline SDL_Color named_color(std::string_view name) {
  const auto digits = [&](std::string_view hex) -> SDL_Color {
    std::uint32_t v = 0;
    for (char ch : hex) {
      const int d = ch >= '0' && ch <= '9' ? ch - '0' : ch >= 'a' && ch <= 'f' ? ch - 'a' + 10 : ch >= 'A' && ch <= 'F' ? ch - 'A' + 10 : -1;
      if (d < 0) throw_error<ValueError>("invalid color name");
      v = v << 4 | static_cast<std::uint32_t>(d);
    }
    if (hex.size() == 6) v = v << 8 | 0xff;
    return {Uint8(v >> 24), Uint8(v >> 16), Uint8(v >> 8), Uint8(v)};
  };
  if (name.size() > 1 && name[0] == '#' && (name.size() == 7 || name.size() == 9)) return digits(name.substr(1));
  if (name.size() > 2 && name[0] == '0' && name[1] == 'x' && (name.size() == 8 || name.size() == 10))
    return digits(name.substr(2));
  std::string plain;
  for (char ch : name)
    if (ch != ' ') plain += ch >= 'A' && ch <= 'Z' ? static_cast<char>(ch + 32) : ch;
  const auto* found = std::lower_bound(std::begin(kColors), std::end(kColors), plain, [](const NamedColor& c, const std::string& n) { return c.name < n; });
  if (found == std::end(kColors) || found->name != plain) throw_error<ValueError>("invalid color name");
  return {Uint8(found->rgba >> 24), Uint8(found->rgba >> 16), Uint8(found->rgba >> 8), Uint8(found->rgba)};
}
}  // namespace core

}  // namespace py::pygame
