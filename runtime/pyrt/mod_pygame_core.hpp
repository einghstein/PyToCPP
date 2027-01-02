// pygame on SDL2, the common part: pygame.error, and how pygame reads numbers, points,
// rectangles and colours from whatever the program passes (tuples, lists, Rect, Vector2...).
//
// Arguments arrive with their own C++ types.  The usual ones are read directly; everything
// else goes through py::Any and is looked at while the program runs.
#pragma once

#define SDL_MAIN_HANDLED
#if __has_include(<SDL2/SDL.h>)
#include <SDL2/SDL.h>
#elif __has_include(<SDL.h>)
#include <SDL.h>
#else
#error "programs with pygame need SDL2: sudo apt install libsdl2-dev libsdl2-image-dev libsdl2-ttf-dev libsdl2-mixer-dev"
#endif
#undef AUDIO_U8  // also names of pygame
#undef AUDIO_S8
#undef AUDIO_U16LSB
#undef AUDIO_S16LSB
#undef AUDIO_U16MSB
#undef AUDIO_S16MSB
#undef AUDIO_U16
#undef AUDIO_S16
#undef AUDIO_U16SYS
#undef AUDIO_S16SYS

#include <climits>
#include <cmath>
#include <cstring>
#include <functional>
#include <span>
#include <string>
#include <vector>

#include "mod_copy.hpp"
#include "mod_pygame_colors.hpp"
#include "mod_pygame_constants.hpp"

namespace py::pygame {

class error : public PYRT_BASE RuntimeError {
 public:
  using RuntimeError::RuntimeError;
  Str py_type_name() override { return "error"; }
  std::string_view py_module() override { return "pygame"; }
};

class Rect;
class Color;
class Vector2;
class Vector3;
class Surface;

namespace core {

[[noreturn]] inline void fail(std::string_view message) { throw_error<error>(message); }
[[noreturn]] inline void fail_sdl() { fail(SDL_GetError()); }

template <class T>
T* as(const Any& x) { return dynamic_cast<T*>(x.object()); }

// Lists and tuples whose items have a type known in C++.  They are read without py::Any.
template <class T>
inline constexpr bool is_array = false;
template <class T>
inline constexpr bool is_array<List<T>> = true;
template <class T>
inline constexpr bool is_array<VTuple<T>> = true;
template <class... Ts>
inline constexpr bool is_array<Tuple<Ts...>> = true;
template <class T>
std::span<const T> items_of(const List<T>& v) { return v.get() ? std::span<const T>(v.get()->items.data(), v.get()->items.size()) : std::span<const T>(); }
template <class T>
std::span<const T> items_of(const VTuple<T>& v) { return is_none(v) ? std::span<const T>() : v.view(); }

// ---- Numbers -----------------------------------------------------------------------------
inline int cut(double d) { return d > -2147483649.0 && d < 2147483648.0 ? static_cast<int>(d) : INT_MIN; }  // as a C cast on x86
inline int narrow(const Int& i) { return static_cast<int>(i.to_i64()); }

bool any_float(const Any& x, double& out);
inline bool any_int(const Any& x, int& out) {
  if (x.is_int() || x.is_bool()) return out = narrow(x.as_int()), true;
  if (x.is_float()) return out = cut(x.as_float()), true;
  Int i;
  if (!x.object() || x.object()->py_is_array() || !x.object()->py_index(i)) return false;
  return out = narrow(i), true;
}
inline bool any_float(const Any& x, double& out) {
  if (x.is_float()) return out = x.as_float(), true;
  if (x.is_int() || x.is_bool()) return out = to_double(x.as_int()), true;
  Int i;
  if (!x.object() || x.object()->py_is_array()) return false;  // usual, and looking for __float__ is slow
  if (x.object()->py_index(i)) return out = to_double(i), true;
  if (!x.object()->py_hasattr("__float__")) return false;
  return out = x.object()->py_float(), true;
}
template <class T>
bool read_int(const T& v, int& out) {
  if constexpr (std::same_as<T, Int>) return out = narrow(v), true;
  else if constexpr (is_array<T>) return false;
  else if constexpr (std::floating_point<T>) return out = cut(v), true;
  else if constexpr (std::integral<T>) return out = static_cast<int>(v), true;
  else return any_int(Any(v), out);
}
template <class T>
bool read_float(const T& v, double& out) {
  if constexpr (std::same_as<T, Int>) return out = to_double(v), true;
  else if constexpr (is_array<T>) return false;
  else if constexpr (std::is_arithmetic_v<T>) return out = static_cast<double>(v), true;
  else return any_float(Any(v), out);
}
inline bool is_int(const Any& x) {  // a Python int, not something that is turned into one
  return x.is_int() || x.is_bool();
}

// ---- Sequences ---------------------------------------------------------------------------
inline bool is_sequence(const Any& x) {
  Object* o = x.object();
  if (!o) return false;
  if (o->py_is_array()) return true;
  if (o->py_is_dict() || o->py_class()) return false;
  return o->py_is_a("Sequence") || (o->py_hasattr("__getitem__") && o->py_hasattr("__len__"));
}
inline std::int64_t length(const Any& x) { return x.object()->py_len().to_i64(); }
inline Any item(const Any& x, std::int64_t i) { return x.object()->py_getitem(Any(Int(i))); }

// ---- Points ------------------------------------------------------------------------------
struct Point {
  double x = 0, y = 0;
};
bool any_point(const Any& v, Point& out);  // floats: Vector2 and the draw functions
template <class T>
bool read_point(const T& v, Point& out);
struct Cell {
  int x = 0, y = 0;
};
bool any_cell(const Any& v, Cell& out);  // whole numbers, floats lose their fraction
template <class T>
bool read_cell(const T& v, Cell& out);
template <class A, class B>
bool read_cell(const Tuple<A, B>& v, Cell& out) { return read_int(get<0>(v), out.x) && read_int(get<1>(v), out.y); }
template <class A, class B>
bool read_point(const Tuple<A, B>& v, Point& out) { return read_float(get<0>(v), out.x) && read_float(get<1>(v), out.y); }
template <class T>
bool read_cell(const T& v, Cell& out) {
  if constexpr (requires { items_of(v); })
    if (const auto all = items_of(v); all.size() == 2) {
      const auto a = all[0], b = all[1];  // copies: __index__ of an item may change the list
      return read_int(a, out.x) && read_int(b, out.y);
    }
  return any_cell(Any(v), out);
}
template <class T>
bool read_point(const T& v, Point& out) {
  if constexpr (requires { items_of(v); })
    if (const auto all = items_of(v); all.size() == 2) {
      const auto a = all[0], b = all[1];
      return read_float(a, out.x) && read_float(b, out.y);
    }
  return any_point(Any(v), out);
}

// `f(x, y)` or `f((x, y))`.
template <class A, class B>
bool read_cells(const A& a, const B& b, Cell& out) {
  if (is_none(b)) return read_cell(a, out);
  return read_int(a, out.x) && read_int(b, out.y);
}
template <class A, class B>
bool read_points(const A& a, const B& b, Point& out) {
  if (is_none(b)) return read_point(a, out);
  return read_float(a, out.x) && read_float(b, out.y);
}
inline Tuple<Int, Int> pair(int x, int y) { return {Int(x), Int(y)}; }

// ---- Rectangles --------------------------------------------------------------------------
bool any_rect(const Any& v, SDL_Rect& out);
inline bool read_rect(const Ref<Rect>& v, SDL_Rect& out);
template <class A, class B, class C, class D>
bool read_rect(const Tuple<A, B, C, D>& v, SDL_Rect& out) {
  return read_int(get<0>(v), out.x) && read_int(get<1>(v), out.y) && read_int(get<2>(v), out.w) && read_int(get<3>(v), out.h);
}
template <class T>
bool read_rect(const T& v, SDL_Rect& out) { return any_rect(Any(v), out); }
// `f(rect)`, `f((x, y), (w, h))` or `f(x, y, w, h)`.
template <class A, class B, class C, class D>
SDL_Rect rect_from(const A& a, const B& b, const C& c, const D& d, const char* message = "Argument must be rect style object") {
  SDL_Rect r{};
  bool good;
  if (is_none(b)) {
    good = is_none(c) && is_none(d) && read_rect(a, r);
  } else if (is_none(c)) {
    Cell p, s;
    good = is_none(d) && read_cell(a, p) && read_cell(b, s);
    r = {p.x, p.y, s.x, s.y};
  } else {
    good = read_int(a, r.x) && read_int(b, r.y) && read_int(c, r.w) && read_int(d, r.h);
  }
  if (!good) throw_type_error(message);
  return r;
}

// ---- Colours -----------------------------------------------------------------------------
[[noreturn]] inline void bad_color() { throw_error<ValueError>("invalid color argument"); }
SDL_Color named_color(std::string_view name);
// The colour of a str, a tuple, a list or a Color.  An int is not looked at here: for a
// Color it means 0xRRGGBBAA, for a surface it is a pixel value.
bool any_color(const Any& v, SDL_Color& out);
inline bool whole_color(std::span<const Int> v, SDL_Color& out) {  // three or four ints
  for (const Int& part : v)
    if (part < Int(0) || part > Int(255)) bad_color();
  out = {Uint8(v[0].to_i64()), Uint8(v[1].to_i64()), Uint8(v[2].to_i64()), v.size() == 4 ? Uint8(v[3].to_i64()) : Uint8(255)};
  return true;
}
template <class T>
bool read_color(const T& v, SDL_Color& out) {
  if constexpr (std::same_as<T, Str>) return out = named_color(v.view()), true;
  if constexpr (requires { { items_of(v) } -> std::same_as<std::span<const Int>>; })
    if (const auto all = items_of(v); all.size() == 3 || all.size() == 4) return whole_color(all, out);
  return any_color(Any(v), out);
}
template <class A, class B, class C>
bool read_color(const Tuple<A, B, C>& v, SDL_Color& out);
inline bool read_color(const Tuple<Int, Int, Int, Int>& v, SDL_Color& out) {
  const Int all[] = {get<0>(v), get<1>(v), get<2>(v), get<3>(v)};
  return whole_color(all, out);
}

inline std::string shown(double v) {  // "%g"
  char text[40];
  std::snprintf(text, sizeof text, "%g", v);
  return text;
}

// Dynamic calls: `rect.move(...)` on a value of unknown type.
template <class F>
Any with_args(std::string_view name, const Args& args, std::size_t least, std::initializer_list<const char*> names, F f) {
  const BoundArgs a(name, args, names, least);
  if constexpr (std::is_void_v<decltype(f(a))>) {
    f(a);
    return None;
  } else {
    return Any(f(a));
  }
}

inline constexpr const char* kNoDict = " and no __dict__ for setting new attributes";

// What the classes of pygame have in common.  `names` are the methods, " copy move ".
class Base : public Object {
 public:
  Str py_type_name() override { return shown_type().substr(shown_type().rfind('.') + 1); }
  std::string_view py_module() override { return shown_type().substr(0, shown_type().rfind('.')); }
  bool py_hasattr(std::string_view name) override {
    Any value;
    return names().find(" " + std::string(name) + " ") != std::string_view::npos || py::detail::type_has("", name) || read(name, value);
  }
  Any py_getattr(std::string_view name) override {
    Any value;
    if (read(name, value)) return value;
    if (py_hasattr(name)) return Any(Ref<Object>(new py::detail::BoundMethod(Any(Ref<Object>(this)), name)));
    no_attribute(name);
  }
  void py_setattr(std::string_view name, const Any&) override { no_attribute(name, kNoDict); }
  Any py_call_method(std::string_view name, const Args& args) override {
    if (!py_hasattr(name)) no_attribute(name);
    Any value;
    return read(name, value) ? value.call_args(args) : Object::py_call_method(name, args);
  }

 protected:
  virtual std::string_view shown_type() const = 0;  // "pygame.rect.Rect"
  virtual std::string_view names() const = 0;
  virtual bool read(std::string_view, Any&) { return false; }  // the attributes that are not methods
  [[noreturn]] void no_attribute(std::string_view name, const char* rest = "") const {
    throw_error<AttributeError>("'" + std::string(shown_type()) + "' object has no attribute '" + std::string(name) + "'" + rest);
  }
  [[noreturn]] void unhashable() const { throw_type_error("unhashable type: '" + std::string(shown_type()) + "'"); }
};

}  // namespace core
}  // namespace py::pygame
