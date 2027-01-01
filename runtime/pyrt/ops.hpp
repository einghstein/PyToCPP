// The generic operations of Python as free functions, for every type.
//
// These are the fallbacks: scalars, Str, Any, None and Ref<T> are handled here,
// and any other handle through the Object virtuals of the object behind it.
// Headers of other types overload what they can do better or typed, e.g.
//     template <class A, class B> bool eq(const List<A>&, const List<B>&);
// Runtime code must therefore call them unqualified (`eq(a, b)`, not
// `py::eq(a, b)`), so that overloads declared later are found by ADL.
#pragma once

#include "exceptions.hpp"

namespace py {

template <class T>
concept IntLike = std::integral<T> || std::same_as<T, Int>;      // bool too
template <class T>
concept Number = IntLike<T> || std::floating_point<T>;
template <class T>
concept StrLike = std::same_as<T, Str> || std::convertible_to<const T&, std::string_view>;
// A null handle to a counted object.
template <class T>
concept Handle = requires(const T& h) { { h.get() } -> std::convertible_to<const Object*>; };
// Also types that hold None without a counted object: VTuple<Int>.
template <class T>
concept Nullable = Handle<T> || requires(const T& h) { { h.null() } -> std::same_as<bool>; };

template <class T> Str repr(const T& x);
template <class T> Str str(const T& x);
Str str();                                         // str() == ""
template <class T> Str ascii(const T& x);
template <class T> void append_repr(std::string& out, const T& x);  // out += repr(x), cheaper
template <class T> void append_str(std::string& out, const T& x);
template <class T> bool truthy(const T& x);
template <class T> Int hash(const T& x);
template <class T> std::int64_t hash_raw(const T& x);  // the value of hash(x); overload this one
template <class T> Int len(const T& x);
template <class T> Str type_name(const T& x);
template <class T> Dict<Str, Any> vars(const T& x, bool attribute = false);   // true: x.__dict__
// f(*xs) for a runtime function that takes from Least to Most values.
template <std::size_t Least, std::size_t Most, class X> auto star_args(const X& xs, std::string_view name);
template <class T> Str type_qualname(const T& x);                    // type(x).__qualname__
template <class A, class B> bool same_type(const A& a, const B& b);  // type(a) is type(b)
template <class T> Int id(const T& x);
// Ends the life of temporaries before the end of the block.
template <class... T>
void drop(T&... x) {
  const auto one = [](auto& t) {
    using V = std::remove_reference_t<decltype(t)>;
    if constexpr (requires { t = V(); }) t = V();
  };
  (one(x), ...);
}

template <class A, class B> bool eq(const A& a, const B& b);
template <class A, class B> bool ne(const A& a, const B& b);
template <class A, class B> bool lt(const A& a, const B& b);
template <class A, class B> bool le(const A& a, const B& b);
template <class A, class B> bool gt(const A& a, const B& b);
template <class A, class B> bool ge(const A& a, const B& b);
template <class T> bool is_none(const T& x);
template <class A, class B> bool is_(const A& a, const B& b);  // `a is b`
template <class C, class T> bool contains(const C& container, const T& item);

template <class A, class B> auto add(const A& a, const B& b);
template <class A, class B> auto sub(const A& a, const B& b);
template <class A, class B> auto mul(const A& a, const B& b);
template <class A, class B> auto truediv(const A& a, const B& b);
template <class A, class B> auto floordiv(const A& a, const B& b);
template <class A, class B> auto mod(const A& a, const B& b);
template <class A, class B> auto divmod(const A& a, const B& b);
template <class A, class B> auto pow_(const A& a, const B& b);   // Any when both are ints
template <class A, class B> auto matmul(const A& a, const B& b);
template <class A, class B> auto bit_and(const A& a, const B& b);
template <class A, class B> auto bit_or(const A& a, const B& b);
template <class A, class B> auto bit_xor(const A& a, const B& b);
template <class A, class B> auto lshift(const A& a, const B& b);
template <class A, class B> auto rshift(const A& a, const B& b);
template <class T> auto invert(const T& x);
template <class T> auto neg(const T& x);
template <class T> auto pos(const T& x);
template <class T> auto abs_(const T& x);
template <class A, class B, class C> Int pow_mod(const A& a, const B& n, const C& m);  // pow(a, n, m)

template <class X, class I> decltype(auto) index(const X& x, const I& i);  // x[i]

// Checked conversion (docs/DESIGN.md section 3).  Pairs of types that cast()
// does not know itself are added by specialising CastTraits:
//     template <class T, class F> struct CastTraits<List<T>, F> { static List<T> cast(const F&); };
template <class To, class From>
struct CastTraits;
template <class To, class From>
To cast(From&& x);

// ---- int(), float(), bool(), round() and friends -----------------------------
inline Int int_() { return 0; }
template <class T> Int int_(const T& x);
Int int_(const Str& text, const Int& base);
template <class A>
  requires(!StrLike<A> && !Handle<A>)
Int int_(const A& text, const Any& base);
inline double float_() { return 0.0; }
template <class T> double float_(const T& x);
inline bool bool_() { return false; }
template <class T> bool bool_(const T& x) { return truthy(x); }
Int parse_int(std::string_view text, std::int64_t base);   // ValueError
double parse_float(std::string_view text);                 // ValueError

template <class T> auto round(const T& x);
template <class T, class N> auto round(const T& x, const N& ndigits);
template <class T> Str bin(const T& x);
template <class T> Str oct(const T& x);
template <class T> Str hex(const T& x);

inline Int int_identity(const Int& x) { return x; }
inline Int int_zero(const Int&) { return 0; }
inline Int int_one(const Int&) { return 1; }
inline bool int_true(const Int&) { return true; }
inline Int int_bit_length(const Int& x) { return bit_length(x); }
inline Int int_bit_count(const Int& x) { return bit_count(x); }
Tuple<Int, Int> int_as_integer_ratio(const Int& x);
inline double float_identity(double x) { return x; }
inline double float_zero(double) { return 0.0; }
inline bool float_is_integer(double x) { return std::isfinite(x) && std::floor(x) == x; }
Str float_hex(double x);
double float_fromhex(const Str& s);
Tuple<Int, Int> float_as_integer_ratio(double x);

Ref<Object> object();  // object(): a unique featureless value
template <class T> bool callable(const T& x);
bool is_a(const Any& x, std::string_view abc);  // isinstance(x, collections.abc.Mapping) and so on

// ---- == != < <= > >= on every Python value ------------------------------------
// Pairs of plain numbers are left to Int's own and the built-in operators.
template <class A, class B>
concept Comparable = (PyValue<A> || PyValue<B>) && !(Number<A> && Number<B>) &&
                     (PyValue<A> || Number<A> || StrLike<A>) && (PyValue<B> || Number<B> || StrLike<B>);
#define PYRT_COMPARE(op, function)      \
  template <class A, class B>           \
    requires Comparable<A, B>           \
  bool operator op(const A& a, const B& b) { return function(a, b); }
PYRT_COMPARE(==, eq)
PYRT_COMPARE(!=, ne)
PYRT_COMPARE(<, lt)
PYRT_COMPARE(<=, le)
PYRT_COMPARE(>, gt)
PYRT_COMPARE(>=, ge)
#undef PYRT_COMPARE

}  // namespace py
