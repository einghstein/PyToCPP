// numpy: the bodies of the functions declared in mod_numpy_ops.hpp (operators, reductions and products).
// See PYRT_NUMPY_OBJECT in mod_numpy_core.hpp.
#pragma once

namespace py::numpy {
PYRT_NP Array binary(Op op, const Operand& x, const Operand& y, ndarray* out) {
  Kind k = core::kind_for(op, x, y);
  if (op == Op::Pow && y.weak == Operand::WeakInt && y.i == 2 && !x.weak && x.a->kind == Kind::Bool) k = Kind::I8;   // numpy's square()
  // comparing with a Python int that the type cannot hold is allowed
  if (op >= Op::Eq && (x.weak == Operand::WeakInt || y.weak == Operand::WeakInt) && is_integer(k) && k != Kind::I64) k = k == Kind::U64 ? k : Kind::I64;
  if (op >= Op::Eq && k == Kind::U64 && (x.weak || y.weak) && (x.weak ? x.i : y.i) < 0) k = Kind::F64;
  if (op >= Op::Eq && !x.weak && !y.weak && k == Kind::F64 && is_integer(x.a->kind) && is_integer(y.a->kind)) {   // int64 with uint64: exact
    const Array a = binary(Op::Lt, x.a, 0), b = binary(Op::Lt, y.a, 0);
    const Array same = binary(op, x.a->astype(Kind::U64), y.a->astype(Kind::U64));
    const Array differs = binary(Op::Or, a, b);
    const bool less_first = op == Op::Lt || op == Op::Le;
    const Array sided = op == Op::Eq ? ndarray::number(false) : op == Op::Ne ? ndarray::number(true) : less_first ? a : b;
    return binary(Op::Or, binary(Op::And, differs, sided), binary(Op::And, binary(Op::Eq, differs, false), same));
  }
  if ((is_float(k) && op >= Op::And && op <= Op::RShift) || (k == Kind::Bool && op == Op::Sub)) core::no_loop(kOpNames[static_cast<int>(op)]);
  const Array a = x.as(k), b = y.as(k);
  const Dims shape = broadcast(a->shape_, b->shape_);
  const Kind r = core::gives_bool(op) ? Kind::Bool : k;
  Array into;
  if (out) {
    if (!(shape == out->shape_))
      fail("non-broadcastable output operand with shape " + out->shape_.joined() + " doesn't match the broadcast shape " + shape.joined());
    const bool fits = is_float(out->kind) || r == Kind::Bool || (is_integer(out->kind) && is_integer(r) && !(is_signed(r) && is_unsigned(out->kind)));
    if (out->kind != r && !fits)
      throw_new<UFuncTypeError>(Str("Cannot cast ufunc '" + std::string(kOpNames[static_cast<int>(op)]) + "' output from dtype('" + name_of(r) +
                               "') to dtype('" + name_of(out->kind) + "') with casting rule 'same_kind'"));
    // a += a[::-1] reads what it overwrites
    const auto shares = [&](const Array& v) { return v.get() != out && (v->base.get() == out || (v->base.get() && v->base.get() == out->base.get()) || out->base.get() == v.get()); };
    into = out->kind != r || shares(a) || shares(b) ? ndarray::make(r, shape) : Array(out);
  } else into = ndarray::make(r, shape);
  const bool done = visit(k, [&](auto t) {
    using T = decltype(t);
    if constexpr (std::is_floating_point_v<T>)
      if (op == Op::Pow && b->shape_.n == 0 && b->at<T>() == T(2))
        return core::apply2<T, T>(shape, *a, *b, *into, [](T v, T) { return v * v; }), true;
    return core::with_function<T>(op, [&](auto f) {
      using R = decltype(f(T(), T()));
      core::apply2<T, R>(shape, *a, *b, *into, f);
    });
  });
  if (!done) core::no_loop(kOpNames[static_cast<int>(op)]);
  if (out) {
    if (into.get() != out) core::assign(*out, into->kind == out->kind ? into : into->astype(out->kind));
    return Array(out);
  }
  return into->scalar_if_0d();
}
namespace core {
PYRT_NP Kind common_kind(const Operand& x, const Operand& y) {
  if (x.weak && y.weak) return joined_kind(x.kind(), y.kind());
  if (!x.weak && !y.weak) return joined_kind(x.a->kind, y.a->kind);
  const Operand& weak = x.weak ? x : y;
  const Kind k = (x.weak ? y : x).a->kind;
  if (weak.weak == Operand::WeakInt) return k == Kind::Bool ? Kind::I64 : k;
  return is_float(k) ? k : Kind::F64;
}
PYRT_NP Kind kind_for(Op op, const Operand& x, const Operand& y) {
  Kind k = common_kind(x, y);
  if (needs_float(op) && !is_float(k)) {
    if (op != Op::Div && size_of(k) == 1) no_float16(kOpNames[static_cast<int>(op)]);
    return op != Op::Div && size_of(k) == 2 ? Kind::F32 : Kind::F64;
  }
  if (k == Kind::Bool && (op == Op::FloorDiv || op == Op::Mod || op == Op::Pow || op == Op::LShift || op == Op::RShift || op == Op::FMod)) return Kind::I8;
  return k;
}
}  // namespace core
PYRT_NP Array in_place(Op op, const Array& a, const Operand& b) {
  if (a->scalar) return binary(op, a, b);
  if (!a->writeable) fail("output array is read-only");
  return binary(op, a, b, a.get());
}
PYRT_NP Array negative(const Array& a) {
  if (a->kind == Kind::Bool) fail<TypeError>("The numpy boolean negative, the `-` operator, is not supported, use the `~` operator or the logical_not function instead.");
  return visit(a->kind, [&](auto t) -> Array {
    using T = decltype(t);
    return core::map<T, T>(*a, [](T v) -> T { if constexpr (std::is_integral_v<T>) return static_cast<T>(0 - static_cast<std::uint64_t>(v)); else return -v; });
  });
}
PYRT_NP Array absolute(const Array& a) {
  return visit(a->kind, [&](auto t) -> Array {
    using T = decltype(t);
    return core::map<T, T>(*a, [](T v) -> T {
      if constexpr (std::is_floating_point_v<T>) return std::fabs(v);
      else if constexpr (std::is_signed_v<T>) return v < 0 ? static_cast<T>(0 - static_cast<std::uint64_t>(v)) : v;
      else return v;
    });
  });
}
PYRT_NP Array invert(const Array& a) {
  if (is_float(a->kind)) core::no_loop("invert");
  return visit(a->kind, [&](auto t) -> Array {
    using T = decltype(t);
    if constexpr (std::is_floating_point_v<T>) return a;
    else return core::map<T, T>(*a, [](T v) -> T { if constexpr (std::same_as<T, bool>) return !v; else return static_cast<T>(~v); });
  });
}
PYRT_NP Array sign(const Array& a) {
  if (a->kind == Kind::Bool) core::no_loop("sign");
  return visit(a->kind, [&](auto t) -> Array {
    using T = decltype(t);
    return core::map<T, T>(*a, [](T v) -> T { return v > T(0) ? T(1) : v < T(0) ? static_cast<T>(-1) : v == T(0) ? T(0) : v; });
  });
}
PYRT_NP Array floor(const Array& a) { return whole_part(a, [](auto v) { return std::floor(v); }); }
PYRT_NP Array ceil(const Array& a) { return whole_part(a, [](auto v) { return std::ceil(v); }); }
PYRT_NP Array trunc(const Array& a) { return whole_part(a, [](auto v) { return std::trunc(v); }); }
PYRT_NP Array isnan(const Array& a) { return test_float(a, false, [](auto v) { return std::isnan(v); }); }
PYRT_NP Array isinf(const Array& a) { return test_float(a, false, [](auto v) { return std::isinf(v); }); }
PYRT_NP Array isfinite(const Array& a) { return test_float(a, true, [](auto v) { return std::isfinite(v); }); }
PYRT_NP Array signbit(const Array& a) {
  return visit(a->kind, [&](auto t) -> Array {
    using T = decltype(t);
    return core::map<T, bool>(*a, [](T v) { if constexpr (std::is_floating_point_v<T>) return std::signbit(v); else return v < T(0); });
  });
}
PYRT_NP Array logical_not(const Array& a) {
  return visit(a->kind, [&](auto t) -> Array {
    using T = decltype(t);
    return core::map<T, bool>(*a, [](T v) { return v == T(0); });
  });
}
PYRT_NP Array ndarray::round_(const Int& digits) const {
  if (!scalar || kind == Kind::Bool)
    fail<TypeError>(std::string("type numpy.") + (scalar ? "bool" : "ndarray") + " doesn't define __round__ method");
  return round(digits);
}
PYRT_NP Array ndarray::round(const Int& decimals) const {
  const Array self(const_cast<ndarray*>(this));
  const std::int64_t n = decimals.to_i64();
  if (!is_float(kind)) {
    if (kind == Kind::Bool) {
      if (n == 0) core::no_float16("round");
      fail<UFuncTypeError>("Cannot cast ufunc 'multiply' output from dtype('float64') to dtype('bool') with casting rule 'same_kind'");
    }
    if (n >= 0) return copy()->scalar_if_0d();
    const double by = std::pow(10.0, static_cast<double>(-n));
    return binary(Op::Mul, rint(binary(Op::Div, self, by)), by)->astype(kind);
  }
  if (n == 0) return rint(self);
  const double by = std::pow(10.0, static_cast<double>(std::abs(n)));
  return n > 0 ? binary(Op::Div, rint(binary(Op::Mul, self, by)), by) : binary(Op::Mul, rint(binary(Op::Div, self, by)), by);
}
namespace core {
PYRT_NP int axis_in(std::int64_t axis, int ndim) {
  if (axis < -ndim || axis >= ndim)
    throw_new<AxisError>(Str("axis " + std::to_string(axis) + " is out of bounds for array of dimension " + std::to_string(ndim)));
  return static_cast<int>(axis < 0 ? axis + ndim : axis);
}
PYRT_NP unsigned axes_of(const Any& axis, int ndim) {
  if (axis.is_none()) return (1u << ndim) - 1;
  if (axis.is_int() && ndim == 0 && (axis.as_int() == Int(0) || axis.as_int() == Int(-1))) return 0;
  if (axis.is_int()) return 1u << axis_in(axis.as_int().to_i64(), ndim);
  unsigned out = 0;
  const Dims listed = dims_of(axis);
  for (int i = 0; i < listed.n; ++i) {
    const unsigned bit = 1u << axis_in(listed[i], ndim);
    if (out & bit) fail("duplicate value in 'axis'");
    out |= bit;
  }
  return out;
}
PYRT_NP Reduced reduced(const ndarray& a, unsigned axes, Kind k) {
  Reduced r;
  Dims kept;
  for (int i = 0; i < a.shape_.n; ++i) {
    if (axes >> i & 1) r.each *= a.shape_[i];
    else kept.push(a.shape_[i]);
  }
  r.out = ndarray::make(k, kept);
  r.steps.n = a.shape_.n;
  for (int i = 0, j = 0; i < a.shape_.n; ++i) r.steps[i] = axes >> i & 1 ? 0 : r.out->strides[j++];
  return r;
}
PYRT_NP Array finished(const Reduced& r, const ndarray& a, unsigned axes, bool keepdims) {
  if (!keepdims || a.shape_.n == 0) return r.out->scalar_if_0d();
  Dims shape = a.shape_;
  for (int i = 0; i < shape.n; ++i)
    if (axes >> i & 1) shape[i] = 1;
  return r.out->reshaped(shape);
}
PYRT_NP Kind sum_kind(Kind k, const Any& type) {
  if (!type.is_none()) return to_kind(type);
  if (is_float(k)) return k;
  return is_unsigned(k) ? Kind::U64 : Kind::I64;
}
PYRT_NP Array add_up(const ndarray& input, unsigned axes, Kind k, bool keepdims) {
  const Array same = input.kind == k ? Array(const_cast<ndarray*>(&input)) : input.astype(k);
  const ndarray& a = *same;
  Reduced r = reduced(a, axes, k);
  visit(k, [&](auto t) {
    using T = decltype(t);
    if constexpr (std::is_floating_point_v<T>) {
      T* o = reinterpret_cast<T*>(r.out->p);
      std::fill(o, o + r.out->count(), T(0));
      // numpy adds along the innermost axes in pieces of 8192 numbers.  A piece that lies in several
      // rows is put together first.
      constexpr std::int64_t kPiece = 8192;
      int several = 0;
      for (int i = 0; i < a.shape_.n; ++i) several += (axes >> i & 1) && a.shape_[i] != 1;
      const bool gather = several > 1 && !a.contiguous();
      std::vector<T> piece;
      char* into = nullptr;
      const auto flush = [&] {
        if (!piece.empty()) *reinterpret_cast<T*>(into) += pairwise<T>(reinterpret_cast<const char*>(piece.data()), std::ssize(piece), sizeof(T));
        piece.clear();
      };
      if (gather) piece.reserve(static_cast<std::size_t>(std::min(kPiece, a.count())));
      loop<2>(a.shape_, {&r.steps, &a.strides}, {r.out->p, a.p}, [&](std::array<char*, 2> at, std::array<std::int64_t, 2> by, std::int64_t n) {
        if (by[0] == sizeof(T) && by[1] == sizeof(T)) {
          onto(reinterpret_cast<T*>(at[0]), reinterpret_cast<const T*>(at[1]), n, [](T x, T y) { return x + y; });
        } else if (by[0] != 0) {
          for (std::int64_t i = 0; i < n; ++i) *reinterpret_cast<T*>(at[0] + i * by[0]) += *reinterpret_cast<const T*>(at[1] + i * by[1]);
        } else if (gather) {
          if (at[0] != into) flush(), into = at[0];
          for (std::int64_t i = 0; i < n; ++i) {
            piece.push_back(*reinterpret_cast<const T*>(at[1] + i * by[1]));
            if (std::ssize(piece) == kPiece) flush();
          }
        } else {
          for (std::int64_t i = 0; i < n; i += kPiece)
            *reinterpret_cast<T*>(at[0]) += pairwise<T>(at[1] + i * by[1], std::min(kPiece, n - i), by[1]);
        }
      }, true);
      flush();
    } else fold<T>(a, r, T(0), [](T x, T y) { if constexpr (std::same_as<T, bool>) return x || y; else return wrapping(x, y, [](auto p, auto q) { return p + q; }); });
  });
  return finished(r, a, axes, keepdims);
}
PYRT_NP Array extreme(const ndarray& a, const Any& axis, bool keepdims, bool largest) {
  const unsigned axes = axes_of(axis, a.shape_.n);
  Reduced r = reduced(a, axes, a.kind);
  if (r.each == 0 && r.out->count())
    fail(std::string("zero-size array to reduction operation ") + (largest ? "maximum" : "minimum") + " which has no identity");
  visit(a.kind, [&](auto t) {
    using T = decltype(t);
    using L = std::numeric_limits<T>;
    T start;
    if constexpr (std::is_floating_point_v<T>) start = largest ? -L::infinity() : L::infinity();
    else start = largest ? L::lowest() : L::max();
    if (largest) fold<T>(a, r, start, [](T x, T y) -> T { if constexpr (std::is_floating_point_v<T>) return x >= y || std::isnan(x) ? x : y; else return std::max(x, y); });
    else fold<T>(a, r, start, [](T x, T y) -> T { if constexpr (std::is_floating_point_v<T>) return x <= y || std::isnan(x) ? x : y; else return std::min(x, y); });
  });
  return finished(r, a, axes, keepdims);
}
PYRT_NP Array arg_extreme(const ndarray& input, const Any& axis, bool keepdims, bool largest) {
  const Array flat = axis.is_none() || input.shape_.n == 0 ? input.reshaped({-1}) : Array(const_cast<ndarray*>(&input));
  const ndarray& a = *flat;
  const int along = axis.is_none() ? 0 : axis_in(axis.as_int().to_i64(), std::max(a.shape_.n, 1));
  if (a.shape_[along] == 0) fail(std::string("attempt to get ") + (largest ? "argmax" : "argmin") + " of an empty sequence");
  Dims shape = a.shape_;
  shape.erase(along);
  Array out = ndarray::make(Kind::I64, shape);
  visit(a.kind, [&](auto t) {
    using T = decltype(t);
    lines(a, along, *out, 0, [largest](const char* p, std::int64_t step, std::int64_t n, char* q) {
      T best = *reinterpret_cast<const T*>(p);
      std::int64_t at = 0;
      for (std::int64_t i = 1; i < n && best == best; ++i) {
        const T v = *reinterpret_cast<const T*>(p + i * step);
        if (largest ? v > best : v < best) best = v, at = i;
        else if (v != v) best = v, at = i;
      }
      *reinterpret_cast<std::int64_t*>(q) = at;
    });
  });
  if (keepdims && input.shape_.n) {
    Dims kept = input.shape_;
    for (int i = 0; i < kept.n; ++i)
      if (axis.is_none() || i == along) kept[i] = 1;
    return out->reshaped(kept);
  }
  return out->scalar_if_0d();
}
}  // namespace core
PYRT_NP Array ndarray::prod(const Any& axis, const Any& type, bool keepdims) const {
  const Kind k = core::sum_kind(kind, type);
  const Array a = astype(k);
  const unsigned axes = core::axes_of(axis, shape_.n);
  core::Reduced r = core::reduced(*a, axes, k);
  visit(k, [&](auto t) {
    using T = decltype(t);
    core::fold<T>(*a, r, T(1), [](T x, T y) { if constexpr (std::same_as<T, bool>) return x && y; else return core::wrapping(x, y, [](auto p, auto q) { return p * q; }); });
  });
  return core::finished(r, *a, axes, keepdims);
}
PYRT_NP Array ndarray::all(const Any& axis, bool keepdims) const {
  const Array a = astype(Kind::Bool);
  const unsigned axes = core::axes_of(axis, shape_.n);
  core::Reduced r = core::reduced(*a, axes, Kind::Bool);
  core::fold<bool>(*a, r, true, [](bool x, bool y) { return x && y; });
  return core::finished(r, *a, axes, keepdims);
}
PYRT_NP Array ndarray::any(const Any& axis, bool keepdims) const {
  const Array a = astype(Kind::Bool);
  const unsigned axes = core::axes_of(axis, shape_.n);
  core::Reduced r = core::reduced(*a, axes, Kind::Bool);
  core::fold<bool>(*a, r, false, [](bool x, bool y) { return x || y; });
  return core::finished(r, *a, axes, keepdims);
}
PYRT_NP Array ndarray::mean(const Any& axis, const Any& type, bool keepdims) const {
  if (axis.is_int()) core::axis_in(axis.as_int().to_i64(), shape_.n);
  const unsigned axes = core::axes_of(axis, shape_.n);
  const Kind k = !type.is_none() ? core::to_kind(type) : is_float(kind) ? kind : Kind::F64;
  std::int64_t each = 1;
  for (int i = 0; i < shape_.n; ++i)
    if (axes >> i & 1) each *= shape_[i];
  return binary(Op::Div, core::add_up(*this, axes, k, keepdims), ndarray::number(is_float(k) ? k : Kind::F64, static_cast<double>(each)));
}
PYRT_NP Array ndarray::var(const Any& axis, const Any& type, double ddof, bool keepdims) const {
  if (axis.is_int()) core::axis_in(axis.as_int().to_i64(), shape_.n);
  const unsigned axes = core::axes_of(axis, shape_.n);
  const Kind k = !type.is_none() ? core::to_kind(type) : is_float(kind) ? kind : Kind::F64;
  const Array a = astype(k);
  std::int64_t each = 1;
  for (int i = 0; i < shape_.n; ++i)
    if (axes >> i & 1) each *= shape_[i];
  const Array middle = binary(Op::Div, core::add_up(*a, axes, k, true), ndarray::number(k, static_cast<double>(each)));
  const Array off = binary(Op::Sub, a, middle);
  const Array squares = binary(Op::Mul, off, off);
  return binary(Op::Div, core::add_up(*squares, axes, k, keepdims), ndarray::number(k, std::max(static_cast<double>(each) - ddof, 0.0)));
}
PYRT_NP Array matmul(const Operand& x, const Operand& y) {
  if (x.ndim() == 0 || y.ndim() == 0)
    fail(std::string("matmul: Input operand ") + (x.ndim() == 0 ? "0" : "1") +
         " does not have enough dimensions (has 0, gufunc core with signature (n?,k),(k,m?)->(n?,m?) requires 1)");
  const Kind k = core::common_kind(x, y);
  Array a = x.as(k), b = y.as(k);
  const bool row = a->shape_.n == 1, column = b->shape_.n == 1;
  if (row) a = a->reshaped({1, a->shape_[0]});
  if (column) b = b->reshaped({b->shape_[0], 1});
  const int an = a->shape_.n, bn = b->shape_.n;
  const std::int64_t rows = a->shape_[an - 2], inner = a->shape_[an - 1], columns = b->shape_[bn - 1];
  if (b->shape_[bn - 2] != inner)
    fail("matmul: Input operand 1 has a mismatch in its core dimension 0, with gufunc signature (n?,k),(k,m?)->(n?,m?) (size " +
         std::to_string(b->shape_[bn - 2]) + " is different from " + std::to_string(inner) + ")");
  Dims outer_a = a->shape_, outer_b = b->shape_;
  outer_a.n -= 2, outer_b.n -= 2;
  const Dims outer = broadcast(outer_a, outer_b);
  Dims shape = outer;
  shape.push(rows), shape.push(columns);
  Array out = ndarray::make(k, shape);
  Dims full_a = outer, full_b = outer;
  full_a.push(rows), full_a.push(inner), full_b.push(inner), full_b.push(columns);
  const Dims sa = steps_in(*a, full_a), sb = steps_in(*b, full_b);
  std::int64_t index[kMaxDims] = {};
  const char *pa = a->p, *pb = b->p;
  const std::int64_t block = rows * columns * size_of(k);
  for (std::int64_t i = 0, all = outer.product(); i < all; ++i) {
    visit(k, [&](auto t) {
      core::multiply<decltype(t)>(*a, *b, out->p + i * block, rows, inner, columns, pa, pb, sa[outer.n], sa[outer.n + 1], sb[outer.n], sb[outer.n + 1]);
    });
    for (int d = outer.n - 1; d >= 0; --d) {
      pa += sa[d], pb += sb[d];
      if (++index[d] < outer[d]) break;
      pa -= sa[d] * outer[d], pb -= sb[d] * outer[d], index[d] = 0;
    }
  }
  if (!row && !column) return out;
  Dims final = outer;
  if (!row) final.push(rows);
  if (!column) final.push(columns);
  return out->reshaped(final)->scalar_if_0d();
}
PYRT_NP Array dot(const Operand& x, const Operand& y) {
  if (x.ndim() == 0 || y.ndim() == 0) return binary(Op::Mul, x, y);
  const Array &a = x.a, &b = y.a;
  const int an = a->shape_.n, bn = b->shape_.n, key = std::max(bn - 2, 0);
  const std::int64_t n = a->shape_[an - 1], m = b->shape_[key];
  if (n != m)
    fail("shapes " + a->shape_.joined() + " and " + b->shape_.joined() + " not aligned: " + std::to_string(n) + " (dim " +
         std::to_string(an - 1) + ") != " + std::to_string(m) + " (dim " + std::to_string(key) + ")");
  if (an <= 2 && bn <= 2) return matmul(x, y);
  // Every row of `a` with every column of `b`: one product of two matrices.
  Dims shape;
  std::int64_t rows = 1, columns = 1;
  for (int i = 0; i < an - 1; ++i) shape.push(a->shape_[i]), rows *= a->shape_[i];
  for (int i = 0; i < bn; ++i)
    if (i != key) shape.push(b->shape_[i]), columns *= b->shape_[i];
  Array first = b;                                          // the axis to add over comes first
  for (int i = key; i > 0; --i) first = first->swapaxes(i, i - 1);
  return matmul(a->reshaped({rows, n}), first->reshaped({n, columns}))->reshaped(shape);
}
namespace core {
PYRT_NP Op op_of(BinOp op) {
  switch (op) {
    case BinOp::Add: return Op::Add;
    case BinOp::Sub: return Op::Sub;
    case BinOp::Mul: return Op::Mul;
    case BinOp::TrueDiv: return Op::Div;
    case BinOp::FloorDiv: return Op::FloorDiv;
    case BinOp::Mod: return Op::Mod;
    case BinOp::Pow: return Op::Pow;
    case BinOp::And: return Op::And;
    case BinOp::Or: return Op::Or;
    case BinOp::Xor: return Op::Xor;
    case BinOp::LShift: return Op::LShift;
    default: return Op::RShift;
  }
}
PYRT_NP bool can_join(const Any& x) {
  if (x.is_bool() || x.is_int() || x.is_float()) return true;
  Object* o = x.object();
  return o && (detail::object_cast<ndarray>(o) || is_plain_list(x) || o->py_type_name() == "tuple");
}
PYRT_NP bool compared(const ndarray& a, Op op, const Any& other) {
  if (!can_join(other)) {
    if (op == Op::Eq) return false;
    fail<TypeError>("PyToCPP: this comparison of a numpy value with a '" + type_name(other).to_std() + "' is not supported");
  }
  const Array r = binary(op, Array(const_cast<ndarray*>(&a)), Operand(other));
  if (r->shape_.n)                                          // the place expects one bool
    fail<TypeError>("PyToCPP: an array is compared here where its type is not known, which would have to give an array: "
                    "annotate the variable as np.ndarray, or use np.array_equal");
  return r->at<bool>();
}
}  // namespace core
PYRT_NP bool ndarray::py_binop(BinOp op, const Any& other, bool reflected, Any& result) {
  if (op == BinOp::Mul && scalar && !is_float(kind) && kind != Kind::Bool && other.object() && !detail::object_cast<ndarray>(other.object()))
    return result = mul(other, Any(py_int())), true;        // [0] * np.int64(3) repeats the list
  if (!core::can_join(other)) return false;
  const Operand self(Array(this)), o(other);
  if (op == BinOp::MatMul) return result = Any(reflected ? matmul(o, self) : matmul(self, o)), true;
  return result = Any(reflected ? binary(core::op_of(op), o, self) : binary(core::op_of(op), self, o)), true;
}
PYRT_NP bool ndarray::py_unary(UnaryOp op, Any& result) {
  const Array self(this);
  result = Any(op == UnaryOp::Neg ? negative(self) : op == UnaryOp::Pos ? copy() : op == UnaryOp::Invert ? numpy::invert(self) : absolute(self));
  return true;
}
PYRT_NP Any compare(Op op, const Any& a, const Any& b) {
  auto *x = detail::object_cast<ndarray>(a.object()), *y = detail::object_cast<ndarray>(b.object());
  if ((x || y) && core::can_join(a) && core::can_join(b)) return Any(binary(op, Operand(a), Operand(b)));
  switch (op) {
    case Op::Eq: return py::eq(a, b);
    case Op::Ne: return py::ne(a, b);
    case Op::Lt: return py::lt(a, b);
    case Op::Le: return py::le(a, b);
    case Op::Gt: return py::gt(a, b);
    default: return py::ge(a, b);
  }
}
}  // namespace py::numpy
