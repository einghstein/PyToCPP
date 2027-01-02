// pygame.math: Vector2 and Vector3.  They can be changed: `a += b` changes the vector that
// every other name for it shows too.
#pragma once

#include "mod_pygame_rect.hpp"

namespace py::pygame {
template <class V>
class Elementwise;

namespace core {
// Half away from zero, unlike round(x) of Python.
inline double rounded(double v, int digits) {
  const double by = std::pow(10.0, digits);
  return digits ? std::round(v * by) / by : std::round(v);
}


template <class V>
inline constexpr bool is_vector = std::same_as<V, Ref<Vector2>> || std::same_as<V, Ref<Vector3>>;
// What can stand beside a vector in an operator and is no vector itself.
template <class T>
inline constexpr bool is_proxy = false;
template <class V>
inline constexpr bool is_proxy<Ref<Elementwise<V>>> = true;
template <class T>
concept Beside = !is_vector<T> && !is_proxy<T> && !std::same_as<T, Any>;

// Reads exactly n numbers from a vector or a sequence of the same length.
inline bool any_numbers(const Any& v, double* out, int n);
template <class A, class B, class C>
bool read_three(const Tuple<A, B, C>& v, double* out) { return read_float(get<0>(v), out[0]) && read_float(get<1>(v), out[1]) && read_float(get<2>(v), out[2]); }
template <int N, class T>
bool read_numbers(const T& v, double* out) {
  if constexpr (N == 2 && !std::same_as<T, Any>) {
    Point p;
    if (!read_point(v, p)) return false;
    return out[0] = p.x, out[1] = p.y, true;
  } else if constexpr (N == 3 && requires { read_three(v, out); }) {
    return read_three(v, out);
  } else {
    if constexpr (requires { items_of(v); }) {
      if (const auto all = items_of(v); all.size() == N) {
        for (int i = 0; i < N; ++i) {
          if (items_of(v).size() != N) return false;  // __float__ of an item changed the list
          const auto one = items_of(v)[static_cast<std::size_t>(i)];
          if (!read_float(one, out[i])) return false;
        }
        return true;
      }
    }
    return any_numbers(Any(v), out, N);
  }
}
}  // namespace core

// The methods that both have.  Self has the numbers x, y (and z), at(i) and kSize.
template <class Self, int N>
class VectorBase : public core::Base {
 public:
  static constexpr int kSize = N;
  using V = Ref<Self>;
  double epsilon = 1e-6;

  template <class A = NoneType, class B = NoneType, class C = NoneType>
  void update(const A& a = A(), const B& b = B(), const C& c = C()) {
    double v[3] = {0, 0, 0};
    bool good = true;
    if (!is_none(b)) {
      good = core::read_float(a, v[0]) && core::read_float(b, v[1]) && (N == 2 ? is_none(c) : core::read_float(c, v[2]));
    } else if (!is_none(a)) {
      if (core::read_float(a, v[0])) v[1] = v[2] = v[0];
      else good = core::read_numbers<N>(a, v);
    } else {
      good = std::same_as<A, NoneType>;
    }
    if (!good) wrong_values();
    assign(v);
  }

  V copy() const { return make_from([&](int i) { return get(i); }); }
  template <class T>
  double dot(const T& other) const {
    const Numbers o = numbers(other, "Cannot perform dot product with this type.");
    double sum = 0;
    for (int i = 0; i < N; ++i) sum += get(i) * o.v[i];
    return sum;
  }
  double length_squared() const {
    double sum = 0;
    for (int i = 0; i < N; ++i) sum += get(i) * get(i);
    return sum;
  }
  double length() const { return std::sqrt(length_squared()); }
  V normalize() const {
    V out = copy();
    out->normalize_ip();
    return out;
  }
  void normalize_ip() {
    const double size = length();
    if (size == 0) throw_error<ValueError>("Can't normalize Vector of length Zero");
    for (int i = 0; i < N; ++i) at(i) /= size;
  }
  bool is_normalized() const { return std::fabs(length_squared() - 1) < epsilon; }
  void scale_to_length(double size) {
    const double now = length();
    if (now < epsilon) throw_error<ValueError>("Cannot scale a vector with zero length");
    const double by = size / now;
    for (int i = 0; i < N; ++i) at(i) *= by;
  }
  template <class T>
  V reflect(const T& normal) const {
    Numbers n = numbers(normal, "Expected Vector as argument 1");
    double size = 0, along = 0;
    for (double x : n.v) size += x * x;
    if (size < epsilon) throw_error<ValueError>("Normal must not be of length zero.");
    if (size != 1) {
      size = std::sqrt(size);
      for (double& x : n.v) x /= size;
    }
    for (int i = 0; i < N; ++i) along += get(i) * n.v[i];
    return make_from([&](int i) { return get(i) - 2 * n.v[i] * along; });
  }
  template <class T>
  void reflect_ip(const T& normal) { take(*reflect(normal)); }
  template <class T>
  double distance_squared_to(const T& other) const {
    const Numbers o = same_size(other);
    double sum = 0;
    for (int i = 0; i < N; ++i) sum += (o.v[i] - get(i)) * (o.v[i] - get(i));
    return sum;
  }
  template <class T>
  double distance_to(const T& other) const { return std::sqrt(distance_squared_to(other)); }
  template <class T>
  V lerp(const T& other, double t) const {
    const Numbers o = numbers(other, "Expected Vector as argument 1");
    if (t < 0 || t > 1) throw_error<ValueError>("Argument 2 must be in range [0, 1]");
    return make_from([&](int i) { return get(i) * (1 - t) + o.v[i] * t; });
  }
  template <class T>
  V slerp(const T& other, double t) const {
    const Numbers o = numbers(other, "Argument 1 must be a vector.");
    if (std::fabs(t) > 1) throw_error<ValueError>("Argument 2 must be in range [-1, 1].");
    double mine = 0, theirs = 0, both = 0;
    for (int i = 0; i < N; ++i) mine += get(i) * get(i), theirs += o.v[i] * o.v[i], both += get(i) * o.v[i];
    if (mine < epsilon || theirs < epsilon) throw_error<ValueError>("can't use slerp with Zero-Vector");
    mine = std::sqrt(mine), theirs = std::sqrt(theirs);
    double angle = std::acos(std::clamp(both / (mine * theirs), -1.0, 1.0));
    if (t < 0) angle -= 2 * M_PI, t = -t;
    if (std::fabs(angle) < epsilon || std::fabs(std::fabs(angle) - 2 * M_PI) < epsilon)
      return make_from([&](int i) { return get(i) * (1 - t) + o.v[i] * t; });
    if (std::fabs(std::fabs(angle) - M_PI) < epsilon) throw_error<ValueError>("SLERP with 180 degrees is undefined.");
    const double all = ((theirs - mine) * t + mine) / std::sin(angle);
    const double first = std::sin(angle * (1 - t)) / mine, second = std::sin(angle * t) / theirs;
    return make_from([&](int i) { return (get(i) * first + o.v[i] * second) * all; });
  }
  template <class T>
  V project(const T& other) const {
    const Numbers o = numbers(other, "Expected Vector as argument 1");
    double size = 0, along = 0;
    for (int i = 0; i < N; ++i) size += o.v[i] * o.v[i], along += get(i) * o.v[i];
    if (size < epsilon) throw_error<ValueError>("Cannot project onto a vector with zero length");
    const double by = along / size;
    return make_from([&](int i) { return o.v[i] * by; });
  }
  template <class T>
  V move_towards(const T& target, double most) const {
    V out = copy();
    out->move_towards_ip(target, most);
    return out;
  }
  template <class T>
  void move_towards_ip(const T& target, double most) {
    const Numbers o = numbers(target, "Expected Vector as argument 1");
    if (most == 0) return;
    double delta[N], size = 0;
    for (int i = 0; i < N; ++i) delta[i] = o.v[i] - get(i), size += delta[i] * delta[i];
    size = std::sqrt(size);
    for (int i = 0; i < N; ++i) at(i) = size <= most ? o.v[i] : get(i) + delta[i] * (most / size);
  }
  template <class T = NoneType>
  V clamp_magnitude(double first, const T& second = T()) const {
    V out = copy();
    out->clamp_magnitude_ip(first, second);
    return out;
  }
  template <class T = NoneType>
  void clamp_magnitude_ip(double first, const T& second = T()) {
    double low = 0, high = first;
    if (!is_none(second)) {
      low = first;
      if (!core::read_float(second, high)) throw_type_error("must be real number, not " + type_name_std(Any(second)));
    }
    if (low > high) throw_error<ValueError>("Argument min_length cannot exceed max_length");
    if (low < 0) throw_error<ValueError>("Arguments to Vector.clamp_magnitude must be non-negative");
    const double old = length();
    if (old == 0) throw_error<ValueError>("Cannot clamp a vector with zero length");
    const double by = old > high ? high / old : old < low ? low / old : 1;
    if (by != 1)
      for (int i = 0; i < N; ++i) at(i) *= by;
  }

  double get(int i) const { return const_cast<VectorBase*>(this)->at(i); }
  double& at(int i) { return static_cast<Self*>(this)->number(i); }
  double get_item(const Int& i) const { return get(place(i)); }
  template <class T>
  void set(const Int& i, const T& value) {
    if (!core::read_float(value, at(place(i)))) throw_type_error("must be real number, not " + type_name_std(Any(value)));
  }
  List<double> items() const {
    auto out = List<double>::make();
    for (int i = 0; i < N; ++i) out.append(get(i));
    return out;
  }
  template <class F>
  static V make_from(F f) {
    V out(new Self());
    for (int i = 0; i < N; ++i) out->at(i) = f(i);
    return out;
  }
  void assign(const double* v) {
    for (int i = 0; i < N; ++i) at(i) = v[i];
  }
  void take(const Self& other) {
    for (int i = 0; i < N; ++i) at(i) = other.get(i);
  }

  // Arithmetic.  `other` is a vector or a sequence; false: Python's NotImplemented.
  static bool combine(BinOp op, const Self& a, const double* b, bool reflected, Any& out) {
    switch (op) {
      case BinOp::Add: out = Any(make_from([&](int i) { return a.get(i) + b[i]; })); return true;
      case BinOp::Sub: out = Any(make_from([&](int i) { return reflected ? b[i] - a.get(i) : a.get(i) - b[i]; })); return true;
      case BinOp::Mul: {
        double sum = 0;
        for (int i = 0; i < N; ++i) sum += a.get(i) * b[i];
        return out = Any(sum), true;
      }
      default: return false;
    }
  }
  V scaled(double by) const { return make_from([&](int i) { return get(i) * by; }); }
  V divided(double by) const {
    if (by == 0) throw_error<ZeroDivisionError>("division by zero");
    const double times = 1 / by;
    return make_from([&](int i) { return get(i) * times; });
  }
  V floor_divided(double by) const {
    if (by == 0) throw_error<ZeroDivisionError>("division by zero");
    const double times = 1 / by;
    return make_from([&](int i) { return std::floor(get(i) * times); });
  }

  Str py_repr() override {
    std::string out = N == 2 ? "<Vector2(" : "<Vector3(";
    for (int i = 0; i < N; ++i) out += (i ? ", " : "") + core::shown(get(i));
    return out + ")>";
  }
  Str py_str() override {
    std::string out = "[";
    for (int i = 0; i < N; ++i) out += (i ? ", " : "") + core::shown(get(i));
    return out + "]";
  }
  bool py_bool() override {
    for (int i = 0; i < N; ++i)
      if (get(i) != 0) return true;
    return false;
  }
  Int py_len() override { return N; }
  Int py_hash() override { unhashable(); }
  bool py_eq(const Any& other) override {
    double o[N];
    if (!core::any_numbers(other, o, N)) return false;
    for (int i = 0; i < N; ++i) {
      const double d = get(i) - o[i];
      if (std::isnan(d) || std::fabs(d) >= epsilon) return false;
    }
    return true;
  }
  bool py_lt(const Any&) override { no_order(); }
  bool py_le(const Any&) override { no_order(); }
  bool py_gt(const Any&) override { no_order(); }
  bool py_ge(const Any&) override { no_order(); }
  bool py_contains(const Any& x) override {
    double v;
    if (!core::any_float(x, v)) return false;
    for (int i = 0; i < N; ++i)
      if (std::fabs(get(i) - v) < epsilon) return true;
    return false;
  }
  Any py_getitem(const Any& key) override {
    if (core::as<Slice>(key)) return Any(items()).getitem(key);
    return get_item(to_index(key));
  }
  void py_setitem(const Any& key, const Any& value) override { set(to_index(key), value); }
  Iter<Any> py_iter() override { return Any(items()).object()->py_iter(); }
  Ref<Object> py_copy(CopyMemo*) override { return copy(); }
  bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override {
    double number, o[N];
    if (core::any_float(other, number) && !core::as<Self>(other)) {
      if (op == BinOp::Mul) return result = Any(scaled(number)), true;
      if (reflected) return false;
      if (op == BinOp::TrueDiv) return result = Any(divided(number)), true;
      if (op == BinOp::FloorDiv) return result = Any(floor_divided(number)), true;
      return false;
    }
    return core::any_numbers(other, o, N) && combine(op, static_cast<const Self&>(*this), o, reflected, result);
  }
  bool py_ibinop(BinOp op, const Any& other, Any& result) override {
    Any next;
    if (!py_binop(op, other, false, next)) return false;
    if (const Self* v = core::as<Self>(next)) take(*v), result = Any(self(this));
    else result = next;
    return true;
  }
  bool py_unary(UnaryOp op, Any& result) override {
    if (op == UnaryOp::Neg) return result = Any(scaled(-1)), true;
    if (op == UnaryOp::Pos) return result = Any(copy()), true;
    return false;
  }
  void py_setattr(std::string_view name, const Any& value) override;
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override;

 protected:
  struct Numbers {
    double v[N];
  };
  std::string_view shown_type() const override { return N == 2 ? "pygame.math.Vector2" : "pygame.math.Vector3"; }
  std::string_view names() const override {
    return " angle_to clamp_magnitude clamp_magnitude_ip copy cross distance_squared_to distance_to dot elementwise is_normalized length "
           "length_squared lerp magnitude magnitude_squared move_towards move_towards_ip normalize normalize_ip project reflect "
           "reflect_ip rotate rotate_ip rotate_rad rotate_rad_ip scale_to_length slerp update __len__ __getitem__ __setitem__ __iter__ "
           "__round__ __contains__ __add__ __sub__ __mul__ __truediv__ __floordiv__ __neg__ __pos__ ";
  }
  bool read(std::string_view name, Any& out) override {
    double* one = nullptr;
    int places[3] = {0, 0, 0};
    const int n = letters(name, one, places);
    if (n) out = n == 1 ? Any(*one) : swizzled(n, places);
    else if (name == "epsilon") out = Any(epsilon);
    return n || name == "epsilon";
  }
  template <class T>
  static Numbers numbers(const T& other, const char* message) {
    Numbers o;
    if (!core::read_numbers<N>(other, o.v)) throw_type_error(message);
    return o;
  }
  template <class T>
  static Numbers same_size(const T& other) {
    Numbers o;
    if (!core::read_numbers<N>(other, o.v)) throw_error<ValueError>("Vector and sequence must be the same size");
    return o;
  }

 private:
  virtual bool own_method(std::string_view name) const = 0;
 public:
  bool py_hasattr(std::string_view name) override { return own_method(name) || Base::py_hasattr(name); }
 private:
  virtual Any call_own(std::string_view name, const Args& args) = 0;
  static Any swizzled(const double* v, int n);
  Any swizzled(int n, const int* places) const {
    double v[3] = {0, 0, 0};
    for (int i = 0; i < n; ++i) v[i] = get(places[i]);
    return swizzled(v, n);
  }
  // "x", "xy", "zyx": how many letters, and which numbers they mean; 0 when it is no such name.
  int letters(std::string_view name, double*& one, int* places) {
    if (name.empty() || name.size() > 3) return 0;
    for (std::size_t i = 0; i < name.size(); ++i) {
      const int p = name[i] - 'x';
      if (p < 0 || p >= N) return 0;
      places[i] = p;
    }
    one = &at(places[0]);
    return static_cast<int>(name.size());
  }
  static int place(const Int& index) {
    const std::int64_t i = index.to_i64() < 0 ? index.to_i64() + N : index.to_i64();
    if (i < 0 || i >= N) throw_error<IndexError>("subscript out of range.");
    return static_cast<int>(i);
  }
  [[noreturn]] static void no_order() { throw_type_error("This operation is not supported by vectors"); }
  [[noreturn]] static void wrong_values() {
    const std::string name = N == 2 ? "Vector2" : "Vector3", n = std::to_string(N);
    throw_error<ValueError>(name + " must be set with " + n + " real numbers, a sequence of " + n + " real numbers, or another " + name +
                            " instance");
  }
};

class Vector2 final : public VectorBase<Vector2, 2> {
 public:
  double x = 0, y = 0;

  Vector2() = default;
  Vector2(double x, double y) : x(x), y(y) {}
  template <class A, class B = NoneType>
  explicit Vector2(const A& a, const B& b = B()) { update(a, b); }
  static Ref<Vector2> of(double x, double y) { return Ref<Vector2>(new Vector2(x, y)); }
  double& number(int i) { return i ? y : x; }
  NumberCursor<Vector2, 2> py_cursor();

  Ref<Vector2> xx() const { return of(x, x); }
  Ref<Vector2> xy() const { return of(x, y); }
  Ref<Vector2> yx() const { return of(y, x); }
  Ref<Vector2> yy() const { return of(y, y); }
  template <class T>
  void set_xy(const T& value) {
    const Numbers o = numbers(value, "Expected a sequence of 2 numbers");
    x = o.v[0], y = o.v[1];
  }
  template <class T>
  void set_yx(const T& value) {
    const Numbers o = numbers(value, "Expected a sequence of 2 numbers");
    y = o.v[0], x = o.v[1];
  }
  void rotate_rad_ip(double angle);
  void rotate_ip(double degrees) { rotate_rad_ip(degrees * M_PI / 180.0); }
  Ref<Vector2> rotate_rad(double angle) const {
    Ref<Vector2> out = copy();
    out->rotate_rad_ip(angle);
    return out;
  }
  Ref<Vector2> rotate(double degrees) const { return rotate_rad(degrees * M_PI / 180.0); }
  template <class T>
  double cross(const T& other) const {
    const Numbers o = numbers(other, "cannot calculate cross Product");
    return x * o.v[1] - y * o.v[0];
  }
  template <class T>
  double angle_to(const T& other) const {
    const Numbers o = numbers(other, "expected an vector.");
    return (std::atan2(o.v[1], o.v[0]) - std::atan2(y, x)) * 180.0 / M_PI;
  }
  Tuple<double, double> as_polar() const { return {length(), std::atan2(y, x) * 180.0 / M_PI}; }
  template <class T>
  static Ref<Vector2> from_polar(const T& value) {
    core::Point p;
    if (!core::read_point(value, p)) throw_type_error("Expected a sequence of 2 numbers");
    return of(p.x * std::cos(p.y * M_PI / 180.0), p.x * std::sin(p.y * M_PI / 180.0));
  }
  Ref<Elementwise<Vector2>> elementwise();

 private:
  bool own_method(std::string_view name) const override { return name == "as_polar" || name == "from_polar"; }
  [[gnu::cold]] Any call_own(std::string_view name, const Args& args) override {
    if (name == "as_polar") return core::with_args(name, args, 0, {}, [&](const BoundArgs&) { return as_polar(); });
    if (name == "from_polar") return core::with_args(name, args, 1, {"value"}, [&](const BoundArgs& a) { take(*from_polar(a[0])); });
    return core::with_args(name, args, 1, {"other"}, [&](const BoundArgs& a) { return cross(a[0]); });
  }
};

class Vector3 final : public VectorBase<Vector3, 3> {
 public:
  double x = 0, y = 0, z = 0;

  Vector3() = default;
  template <class A, class B = NoneType, class C = NoneType>
  explicit Vector3(const A& a, const B& b = B(), const C& c = C()) { update(a, b, c); }
  static Ref<Vector3> of(double x, double y, double z) {
    Ref<Vector3> v(new Vector3());
    v->x = x, v->y = y, v->z = z;
    return v;
  }
  double& number(int i) { return i == 0 ? x : i == 1 ? y : z; }
  NumberCursor<Vector3, 3> py_cursor();

  Ref<Vector2> xy() const { return Vector2::of(x, y); }
  Ref<Vector2> xz() const { return Vector2::of(x, z); }
  Ref<Vector2> yz() const { return Vector2::of(y, z); }
  template <class T>
  Ref<Vector3> cross(const T& other) const {
    const Numbers o = numbers(other, "cannot calculate cross Product");
    return of(y * o.v[2] - z * o.v[1], z * o.v[0] - x * o.v[2], x * o.v[1] - y * o.v[0]);
  }
  template <class T>
  double angle_to(const T& other) const {
    const Numbers o = numbers(other, "expected an vector.");
    const double size = std::sqrt((o.v[0] * o.v[0] + o.v[1] * o.v[1] + o.v[2] * o.v[2]) * length_squared());
    if (size == 0) throw_error<ValueError>("angle to zero vector is undefined.");
    return std::acos((x * o.v[0] + y * o.v[1] + z * o.v[2]) / size) * 180.0 / M_PI;
  }
  // Around an axis (any length) by an angle.
  template <class T>
  Ref<Vector3> rotate_rad(double angle, const T& axis) const {
    Numbers a = numbers(axis, "axis must be a 3D Vector");
    double size = a.v[0] * a.v[0] + a.v[1] * a.v[1] + a.v[2] * a.v[2];
    if (size < epsilon) throw_error<ValueError>("Rotation Axis is to close to Zero");
    if (std::fabs(size - 1) > epsilon)
      for (double& v : a.v) v /= std::sqrt(size);
    double s, c;
    turn(angle, s, c);
    const double u = a.v[0], v = a.v[1], w = a.v[2], d = 1 - c;
    return of((c + u * u * d) * x + (u * v * d - w * s) * y + (u * w * d + v * s) * z,
              (v * u * d + w * s) * x + (c + v * v * d) * y + (v * w * d - u * s) * z,
              (w * u * d - v * s) * x + (w * v * d + u * s) * y + (c + w * w * d) * z);
  }
  template <class T>
  Ref<Vector3> rotate(double degrees, const T& axis) const { return rotate_rad(degrees * M_PI / 180.0, axis); }
  template <class T>
  void rotate_ip(double degrees, const T& axis) { take(*rotate(degrees, axis)); }
  Ref<Vector3> rotate_x(double degrees) const {
    double s, c;
    plain_turn(degrees, s, c);
    return of(x, y * c - z * s, y * s + z * c);
  }
  Ref<Vector3> rotate_y(double degrees) const {
    double s, c;
    plain_turn(degrees, s, c);
    return of(x * c + z * s, y, -x * s + z * c);
  }
  Ref<Vector3> rotate_z(double degrees) const {
    double s, c;
    plain_turn(degrees, s, c);
    return of(x * c - y * s, x * s + y * c, z);
  }
  void rotate_x_ip(double degrees) { take(*rotate_x(degrees)); }
  void rotate_y_ip(double degrees) { take(*rotate_y(degrees)); }
  void rotate_z_ip(double degrees) { take(*rotate_z(degrees)); }
  Tuple<double, double, double> as_spherical() const {
    const double r = length();
    if (r == 0) return {0.0, 0.0, 0.0};
    return {r, std::acos(z / r) * 180.0 / M_PI, std::atan2(y, x) * 180.0 / M_PI};
  }
  template <class T>
  static Ref<Vector3> from_spherical(const T& value) {
    const Numbers p = numbers(value, "Expected a sequence of 3 numbers");
    const double theta = p.v[1] * M_PI / 180.0, phi = p.v[2] * M_PI / 180.0;
    return of(p.v[0] * std::sin(theta) * std::cos(phi), p.v[0] * std::sin(theta) * std::sin(phi), p.v[0] * std::cos(theta));
  }
  Ref<Elementwise<Vector3>> elementwise();

 private:
  static void plain_turn(double degrees, double& s, double& c) { s = std::sin(degrees * M_PI / 180.0), c = std::cos(degrees * M_PI / 180.0); }
  static void turn(double angle, double& s, double& c);
  bool own_method(std::string_view name) const override {
    static constexpr std::string_view names = " as_spherical from_spherical rotate_x rotate_y rotate_z rotate_x_ip rotate_y_ip rotate_z_ip ";
    return names.find(" " + std::string(name) + " ") != std::string_view::npos;
  }
  [[gnu::cold]] Any call_own(std::string_view name, const Args& args) override {
    using core::with_args;
    using A = const BoundArgs&;
    if (name == "as_spherical") return with_args(name, args, 0, {}, [&](A) { return as_spherical(); });
    if (name == "from_spherical") return with_args(name, args, 1, {"value"}, [&](A a) { take(*from_spherical(a[0])); });
    if (name == "cross") return with_args(name, args, 1, {"other"}, [&](A a) { return cross(a[0]); });
#define PYRT_TURN(name_) if (name == #name_) return with_args(name, args, 1, {"angle"}, [&](A a) { return name_(a.get<double>(0)); });
    PYRT_TURN(rotate_x) PYRT_TURN(rotate_y) PYRT_TURN(rotate_z) PYRT_TURN(rotate_x_ip) PYRT_TURN(rotate_y_ip) PYRT_TURN(rotate_z_ip)
#undef PYRT_TURN
    return Base::py_call_method(name, args);
  }
};

namespace core {
inline bool any_numbers(const Any& v, double* out, int n) {
  if (!v.object()) return false;
  if (const Vector2* p = as<Vector2>(v)) return n == 2 && (out[0] = p->x, out[1] = p->y, true);
  if (const Vector3* p = as<Vector3>(v)) return n == 3 && (out[0] = p->x, out[1] = p->y, out[2] = p->z, true);
  if (!is_sequence(v) || length(v) != n) return false;
  for (int i = 0; i < n; ++i)
    if (!any_float(item(v, i), out[i])) return false;
  return true;
}
template <>
inline bool read_point(const Ref<Vector2>& v, Point& out) { return v.get() && (out = {v->x, v->y}, true); }
template <>
inline bool read_cell(const Ref<Vector2>& v, Cell& out) { return v.get() && (out = {cut(v->x), cut(v->y)}, true); }
inline bool any_point(const Any& v, Point& out) {
  if (!v.object()) return false;
  if (const Vector2* p = as<Vector2>(v)) return out = {p->x, p->y}, true;
  if (as<Vector3>(v) || !is_sequence(v)) return false;
  if (length(v) == 1) return any_point(item(v, 0), out);
  return length(v) == 2 && any_float(item(v, 0), out.x) && any_float(item(v, 1), out.y);
}
inline bool any_cell(const Any& v, Cell& out) {
  if (!v.object()) return false;
  if (const Vector2* p = as<Vector2>(v)) return out = {cut(p->x), cut(p->y)}, true;
  if (as<Vector3>(v) || !is_sequence(v)) return false;
  if (length(v) == 1) return any_cell(item(v, 0), out);
  return length(v) == 2 && any_int(item(v, 0), out.x) && any_int(item(v, 1), out.y);
}
// Sine and cosine, exact for the multiples of a right angle.  Returns the quarter, or -1.
inline int quarter_turn(double angle, double epsilon, double& reduced) {
  reduced = std::fmod(angle, 2 * M_PI);
  if (reduced < 0) reduced += 2 * M_PI;
  return std::fmod(reduced + epsilon, M_PI_2) < 2 * epsilon ? static_cast<int>((reduced + epsilon) / M_PI_2) % 4 : -1;
}
}  // namespace core

template <class Self, int N>
Any VectorBase<Self, N>::swizzled(const double* v, int n) {
  return n == 2 ? Any(Vector2::of(v[0], v[1])) : Any(Vector3::of(v[0], v[1], v[2]));
}
template <class Self, int N>
void VectorBase<Self, N>::py_setattr(std::string_view name, const Any& value) {
  double* one = nullptr;
  int places[3] = {0, 0, 0};
  const int n = letters(name, one, places);
  if (n == 1) {
    if (!core::any_float(value, *one)) throw_type_error("must be real number, not " + type_name_std(value));
    return;
  }
  if (n) {
    double v[3];
    if (!core::any_numbers(value, v, n)) throw_type_error("Expected a sequence of " + std::to_string(n) + " numbers");
    for (int i = 0; i < n; ++i) at(places[i]) = v[i];
    return;
  }
  if (name == "epsilon" && core::any_float(value, epsilon)) return;
  no_attribute(name, core::kNoDict);
}
template <class Self, int N>
Any VectorBase<Self, N>::py_call_method(std::string_view name, const Args& args) {
  using core::with_args;
  using A = const BoundArgs&;
  Self& me = static_cast<Self&>(*this);
#define PYRT_NONE(method) if (name == #method) return with_args(name, args, 0, {}, [&](A) { return me.method(); });
  PYRT_NONE(copy) PYRT_NONE(length) PYRT_NONE(length_squared) PYRT_NONE(normalize) PYRT_NONE(normalize_ip) PYRT_NONE(is_normalized)
  PYRT_NONE(elementwise)
#undef PYRT_NONE
#define PYRT_ONE(method) if (name == #method) return with_args(name, args, 1, {"other"}, [&](A a) { return me.method(a[0]); });
  PYRT_ONE(dot) PYRT_ONE(reflect) PYRT_ONE(reflect_ip) PYRT_ONE(distance_to) PYRT_ONE(distance_squared_to) PYRT_ONE(project)
  PYRT_ONE(angle_to)
#undef PYRT_ONE
#define PYRT_TWO(method) \
  if (name == #method) return with_args(name, args, 2, {"other", "value"}, [&](A a) { return me.method(a[0], a.get<double>(1)); });
  PYRT_TWO(lerp) PYRT_TWO(slerp) PYRT_TWO(move_towards) PYRT_TWO(move_towards_ip)
#undef PYRT_TWO
  if (name == "magnitude") return with_args(name, args, 0, {}, [&](A) { return length(); });
  if (name == "magnitude_squared") return with_args(name, args, 0, {}, [&](A) { return length_squared(); });
  if (name == "scale_to_length") return with_args(name, args, 1, {"value"}, [&](A a) { scale_to_length(a.get<double>(0)); });
  if (name == "clamp_magnitude") return with_args(name, args, 1, {"min", "max"}, [&](A a) { return clamp_magnitude(a.get<double>(0), a[1]); });
  if (name == "clamp_magnitude_ip") return with_args(name, args, 1, {"min", "max"}, [&](A a) { clamp_magnitude_ip(a.get<double>(0), a[1]); });
  if (name == "update") {
    if (args.pos.empty() && args.kw.empty()) return update(), None;
    return with_args(name, args, 1, {"x", "y", "z"}, [&](A a) { update(a[0], a[1], a[2]); });
  }
  if (name == "__len__") return Int(N);
  if (name == "__getitem__" && args.pos.size() == 1) return py_getitem(args.pos[0]);
  if (name == "__round__") {
    const int digits = args.pos.empty() || args.pos[0].is_none() ? 0 : core::narrow(to_index(args.pos[0]));
    return make_from([&](int i) { return core::rounded(get(i), digits); });
  }
  if constexpr (N == 2) {
#define PYRT_TURN(method) if (name == #method) return with_args(name, args, 1, {"angle"}, [&](A a) { return me.method(a.get<double>(0)); });
    PYRT_TURN(rotate) PYRT_TURN(rotate_ip) PYRT_TURN(rotate_rad) PYRT_TURN(rotate_rad_ip)
#undef PYRT_TURN
  } else {
#define PYRT_TURN(method) \
  if (name == #method) return with_args(name, args, 2, {"angle", "axis"}, [&](A a) { return me.method(a.get<double>(0), a[1]); });
    PYRT_TURN(rotate) PYRT_TURN(rotate_ip) PYRT_TURN(rotate_rad)
#undef PYRT_TURN
  }
  if (name == "cross" || own_method(name)) return call_own(name, args);
  return Base::py_call_method(name, args);
}

inline void Vector2::rotate_rad_ip(double angle) {
  double a;
  const double u = x, v = y;
  switch (core::quarter_turn(angle, epsilon, a)) {
    case 0: return;
    case 1: x = -v, y = u; return;
    case 2: x = -u, y = -v; return;
    case 3: x = v, y = -u; return;
    default: {
      const double s = std::sin(a), c = std::cos(a);
      x = c * u - s * v, y = s * u + c * v;
    }
  }
}
inline void Vector3::turn(double angle, double& s, double& c) {
  double a;
  const int quarter = core::quarter_turn(angle, 1e-6, a);
  if (quarter < 0) s = std::sin(a), c = std::cos(a);
  else s = quarter == 1 ? 1 : quarter == 3 ? -1 : 0, c = quarter == 0 ? 1 : quarter == 2 ? -1 : 0;
}

// v.elementwise(): the next operator works on each number by itself.
template <class V>
class Elementwise final : public core::Base {
 public:
  Ref<V> vector;
  explicit Elementwise(Ref<V> v) : vector(std::move(v)) {}

  bool py_bool() override { return vector->py_bool(); }
  bool py_eq(const Any& other) override {
    double o[3];
    return operand(other, o) && vector->py_eq(Any(V::make_from([&](int i) { return o[i]; })));
  }
  bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override {
    double o[3];
    if (!operand(other, o)) return false;
    const auto f = [&](double a, double b) -> double {
      switch (op) {
        case BinOp::Add: return a + b;
        case BinOp::Sub: return a - b;
        case BinOp::Mul: return a * b;
        case BinOp::TrueDiv:
          if (b == 0) throw_error<ZeroDivisionError>("division by zero");
          return a / b;
        case BinOp::FloorDiv:
          if (b == 0) throw_error<ZeroDivisionError>("division by zero");
          return std::floor(a / b);
        case BinOp::Mod: {
          if (b == 0) throw_error<ZeroDivisionError>("division by zero");
          const double rest = std::fmod(a, b);
          return rest != 0 && (b < 0) != (rest < 0) ? rest + b : rest;
        }
        default: {
          const double p = std::pow(a, b);
          if (a < 0 && std::floor(b) != b) throw_error<ValueError>("negative number cannot be raised to a fractional power");
          if (a == 0 && b < 0) throw_error<ZeroDivisionError>("0.0 cannot be raised to a negative power");
          return p;
        }
      }
    };
    if (op == BinOp::MatMul || op == BinOp::And || op == BinOp::Or || op == BinOp::Xor || op == BinOp::LShift || op == BinOp::RShift)
      return false;
    result = Any(V::make_from([&](int i) { return reflected ? f(o[i], vector->get(i)) : f(vector->get(i), o[i]); }));
    return true;
  }
  bool py_unary(UnaryOp op, Any& result) override {
    if (op == UnaryOp::Invert) return false;
    result = Any(V::make_from([&](int i) {
      const double v = vector->get(i);
      return op == UnaryOp::Neg ? -v : op == UnaryOp::Abs ? std::fabs(v) : v;
    }));
    return true;
  }

 private:
  std::string_view shown_type() const override { return "pygame.math.VectorElementwiseProxy"; }
  std::string_view names() const override { return " "; }
  static bool operand(const Any& x, double* out) {
    if (const Elementwise* e = core::as<Elementwise>(x)) return operand(Any(e->vector), out);
    if (core::any_float(x, out[0])) return out[1] = out[2] = out[0], true;
    return core::as<V>(x) && core::any_numbers(x, out, V::kSize);
  }
};
inline Ref<Elementwise<Vector2>> Vector2::elementwise() { return make<Elementwise<Vector2>>(self(this)); }
inline Ref<Elementwise<Vector3>> Vector3::elementwise() { return make<Elementwise<Vector3>>(self(this)); }

// ---- Functions ---------------------------------------------------------------------------------
namespace core {
inline double number_arg(const Any& x) {
  double v;
  if (!any_float(x, v)) throw_type_error("must be real number, not " + type_name_std(x));
  return v;
}
}  // namespace core
}  // namespace py::pygame

namespace py::pygame_math {
inline double lerp(double a, double b, double weight) {
  if (weight < 0 || weight > 1) throw_error<ValueError>("weight must be in range [0, 1]");
  return a + (b - a) * weight;
}
// One of its arguments, unchanged.
template <class A, class B, class C>
auto clamp(const A& value, const B& low, const C& high) -> decltype(py::max(value, low, high)) {
  if (lt(value, low)) return low;
  if (gt(value, high)) return high;
  return value;
}
}  // namespace py::pygame_math

// ---- Operators -----------------------------------------------------------------------------------
namespace py::pygame {
#define PYRT_VECTOR_OPERATORS(V)                                                                                      \
  inline V operator+(const V& a, const V& b) { return V::element_type::make_from([&](int i) { return a->get(i) + b->get(i); }); } \
  inline V operator-(const V& a, const V& b) { return V::element_type::make_from([&](int i) { return a->get(i) - b->get(i); }); } \
  inline double operator*(const V& a, const V& b) { return a->dot(b); }                                               \
  inline V operator-(const V& a) { return a->scaled(-1); }                                                            \
  inline V operator+(const V& a) { return a->copy(); }                                                                \
  template <Number T> V operator*(const V& a, const T& b) { return a->scaled(core::number_arg(Any(b))); }             \
  template <Number T> V operator*(const T& a, const V& b) { return b->scaled(core::number_arg(Any(a))); }             \
  template <class T> requires(core::Beside<T> && !Number<T>)                                                          \
  double operator*(const V& a, const T& b) { return cast<double>(binop(BinOp::Mul, Any(a), Any(b))); }                \
  template <class T> requires(core::Beside<T> && !Number<T>)                                                          \
  double operator*(const T& a, const V& b) { return cast<double>(binop(BinOp::Mul, Any(b), Any(a))); }                \
  template <core::Beside T> V operator+(const V& a, const T& b) { return cast<V>(binop(BinOp::Add, Any(a), Any(b))); } \
  template <core::Beside T> V operator+(const T& a, const V& b) { return cast<V>(binop(BinOp::Add, Any(a), Any(b))); } \
  template <core::Beside T> V operator-(const V& a, const T& b) { return cast<V>(binop(BinOp::Sub, Any(a), Any(b))); } \
  template <core::Beside T> V operator-(const T& a, const V& b) { return cast<V>(binop(BinOp::Sub, Any(a), Any(b))); } \
  template <class T> const V& operator+=(const V& a, const T& b) { return a->take(*(a + b)), a; }                     \
  template <class T> const V& operator-=(const V& a, const T& b) { return a->take(*(a - b)), a; }                     \
  template <Number T> const V& operator*=(const V& a, const T& b) { return a->take(*(a * b)), a; }                    \
  template <Number T> const V& operator/=(const V& a, const T& b) { return a->take(*a->divided(core::number_arg(Any(b)))), a; }
PYRT_VECTOR_OPERATORS(Ref<Vector2>)
PYRT_VECTOR_OPERATORS(Ref<Vector3>)
#undef PYRT_VECTOR_OPERATORS
#define PYRT_EACH(op, code)                                                                                                          \
  template <class V, class T>                                                                                                        \
  Ref<V> operator op(const Ref<Elementwise<V>>& a, const T& b) { return cast<Ref<V>>(binop(BinOp::code, Any(a), Any(b))); }           \
  template <class V, class T> requires(!core::is_proxy<T>)                                                                           \
  Ref<V> operator op(const T& a, const Ref<Elementwise<V>>& b) { return cast<Ref<V>>(binop(BinOp::code, Any(a), Any(b))); }
PYRT_EACH(+, Add) PYRT_EACH(-, Sub) PYRT_EACH(*, Mul)
#undef PYRT_EACH
template <class V>
Ref<V> operator-(const Ref<Elementwise<V>>& a) { return cast<Ref<V>>(unary(UnaryOp::Neg, Any(a))); }

inline NumberCursor<Vector2, 2> Vector2::py_cursor() { return NumberCursor<Vector2, 2>(this); }
inline NumberCursor<Vector3, 3> Vector3::py_cursor() { return NumberCursor<Vector3, 3>(this); }
}  // namespace py::pygame

namespace py {
template <IntLike I> double index(const Ref<pygame::Vector2>& v, const I& i) { return v->get_item(i); }
template <IntLike I> double index(const Ref<pygame::Vector3>& v, const I& i) { return v->get_item(i); }
template <IntLike I> Int index(const Ref<pygame::Rect>& r, const I& i) { return r->get(i); }
template <IntLike I> Int index(const Ref<pygame::Color>& c, const I& i) { return c->get(i); }

#define PYRT_VECTOR_FUNCTIONS(V)                                                                              \
  template <Number T> V truediv(const V& a, const T& b) { return a->divided(pygame::core::number_arg(Any(b))); }        \
  template <Number T> V floordiv(const V& a, const T& b) { return a->floor_divided(pygame::core::number_arg(Any(b))); } \
  template <class T> requires(Number<T> || std::same_as<T, Any>)                                              \
  void ifloordiv(const V& a, const T& b) { a->take(*a->floor_divided(pygame::core::number_arg(Any(b)))); }     \
  inline V neg(const V& a) { return -a; }                                                                     \
  inline V pos(const V& a) { return +a; }                                                                     \
  inline V round(const V& a) { return V::element_type::make_from([&](int i) { return pygame::core::rounded(a->get(i), 0); }); } \
  template <IntLike T> V round(const V& a, const T& n) { return V::element_type::make_from([&](int i) { return pygame::core::rounded(a->get(i), pygame::core::narrow(to_index(n))); }); }
PYRT_VECTOR_FUNCTIONS(Ref<pygame::Vector2>)
PYRT_VECTOR_FUNCTIONS(Ref<pygame::Vector3>)
#undef PYRT_VECTOR_FUNCTIONS
#define PYRT_EACH(name, code)                                                                                                    \
  template <class V, class T>                                                                                                    \
  Ref<V> name(const Ref<pygame::Elementwise<V>>& a, const T& b) { return cast<Ref<V>>(binop(BinOp::code, Any(a), Any(b))); }      \
  template <class V, class T> requires(!pygame::core::is_proxy<T>)                                                               \
  Ref<V> name(const T& a, const Ref<pygame::Elementwise<V>>& b) { return cast<Ref<V>>(binop(BinOp::code, Any(a), Any(b))); }
PYRT_EACH(truediv, TrueDiv) PYRT_EACH(floordiv, FloorDiv) PYRT_EACH(mod, Mod) PYRT_EACH(pow_, Pow)
#undef PYRT_EACH
template <class V>
Ref<V> abs_(const Ref<pygame::Elementwise<V>>& a) { return cast<Ref<V>>(unary(UnaryOp::Abs, Any(a))); }
inline Ref<pygame::Color> invert(const Ref<pygame::Color>& c) { return c->inverted(); }
}  // namespace py
