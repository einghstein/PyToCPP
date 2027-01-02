// Enum, IntEnum, StrEnum, Flag, IntFlag.
//
// ---- What codegen emits ---------------------------------------------------------
// For a class with members (V is the slot type of ClassInfo.enum_value; the third
// argument is the C++ name of the Python base class, py::Enum may be omitted):
//
//     class Color(Enum):          class Color : public py::EnumOf<Color, py::Int> {
//         RED = 1                  public:
//         GREEN = auto()              inline static py::Ref<Color> RED;
//                                     inline static py::Ref<Color> GREEN;
//                                     ...methods, fields, py_type_name() as usual...
//                                 };
//
//     class Perm(IntFlag): ...    class Perm : public py::EnumOf<Perm, py::Int, py::IntFlag> {
//
// and where the class statement runs, in order:
//
//     Color::RED = Color::py_member("RED", 1);
//     Color::GREEN = Color::py_member("GREEN", Color::py_auto("GREEN"));
//     Color::py_check_unique();             // only for @unique
//
// Inside the class body a member's name is still its plain value:
// `RW = R | W`  ->  Color::RW = Color::py_member("RW", R->value | W->value).
// py_member calls the class's own __init__, if any, with the items of a tuple value
// or with the value itself, and returns the existing member for an alias.
// An Enum class without members (a base with methods only) derives from
// py::Enum / py::IntEnum / ... directly and becomes the third argument of EnumOf.
//
//     Color(x)              Color::py_from_value(x)       ValueError
//     Color["RED"]          Color::py_from_name("RED")    KeyError
//     for c in Color, list(Color), len(Color), any other use as an iterable
//                           Color::py_members()           List<Ref<Color>>, no aliases
//     x in Color            Color::py_contains_value(x)   members and values
//     Color.__members__     Color::py_members_by_name()   Dict<Str, Ref<Color>>, with aliases
//     c.name   c._name_     c->name                       Str
//     c.value  c._value_    c->value                      V  (Any through Ref<py::Enum>)
//     a | b  a & b  a ^ b  ~a                             the same operators; the Flag class
//     x in flags, for f in flags, len(flags), bool(flags) as for every other object
//
// repr, str, format, hash, ==, and < etc. come from the base class.  Members of
// IntEnum and IntFlag work directly in + - * == < and py::floordiv, mod, lshift...
// with result Int; py::cast<py::Int>(c) gives the plain int elsewhere.  StrEnum
// members likewise compare equal to, and cast to, py::Str.
#pragma once

#include "builtins.hpp"

namespace py {

class Enum : public Object {
 public:
  Str name;   // None for a nameless Flag combination
  Any value;

  Str py_type_name() override { return "Enum"; }
  Str py_repr() override;
  Str py_str() override;
  Str py_format(const Str& spec) override { return format(py_str(), spec); }
  Int py_hash() override { return hash(name); }
  Any py_getattr(std::string_view attribute) override;
  bool py_hasattr(std::string_view attribute) override;

  // Members of IntEnum, StrEnum and IntFlag behave as their value does.
  virtual bool py_acts_as_value() const { return false; }
  // For flags: the member or combination with this value, and the single flags
  // that this one consists of.
  virtual Any py_with_value(const Int&) { return None; }
  virtual List<Any> py_parts() { return List<Any>::make(); }
};

namespace detail {

template <class T, class Base>
concept EnumClass = std::derived_from<T, Base>;

inline Any enum_plain(const Any& x);

}  // namespace detail

// What `class Name(str)` stands for: an object with attributes that is a str everywhere else.
class StrClass : public virtual Object {
 public:
  Str _str_value = "";
  Any py_text() const { return Any(_str_value); }

  Str py_type_name() override { return "str"; }
  Str py_str() override { return _str_value; }
  Str py_repr() override { return repr(_str_value); }
  Str py_format(const Str& spec) override { return format(py_str(), spec); }
  Int py_hash() override { return hash(_str_value); }
  bool py_bool() override { return truthy(_str_value); }
  Int py_len() override { return len(_str_value); }
  Int py_int() override { return int_(py_text()); }
  double py_float() override { return float_(py_text()); }
  bool py_eq(const Any& other) override { return eq(py_text(), detail::enum_plain(other)); }
  bool py_lt(const Any& other) override { return lt(py_text(), detail::enum_plain(other)); }
  bool py_le(const Any& other) override { return le(py_text(), detail::enum_plain(other)); }
  bool py_gt(const Any& other) override { return gt(py_text(), detail::enum_plain(other)); }
  bool py_ge(const Any& other) override { return ge(py_text(), detail::enum_plain(other)); }
  bool py_contains(const Any& item) override { return contains(py_text(), detail::enum_plain(item)); }
  Any py_getitem(const Any& key) override { return py_text().getitem(key); }
  Iter<Any> py_iter() override { return Iter<Any>(py_text()); }
  Iter<Str> __iter__() { return Iter<Str>(_str_value); }
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override {
    return py_text().call_method_args(name, args);
  }
  [[gnu::cold]] bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override {
    const Any x = detail::enum_plain(other);
    result = reflected ? binop(op, x, py_text()) : binop(op, py_text(), x);
    return true;
  }
};

namespace detail {

inline Any enum_plain(const Any& x) {
  if (!x.object()) return x;
  const auto* member = dynamic_cast<Enum*>(x.object());
  if (member) return member->py_acts_as_value() ? member->value : x;
  const auto* text = dynamic_cast<StrClass*>(x.object());
  return text ? text->py_text() : x;
}

// enum.bin(): "0b0 0101"
inline std::string enum_bin(const Int& value, std::size_t bits) {
  std::string digits(bin(value < 0 ? ~value : value).view().substr(2));
  if (digits == "0") digits.clear();
  if (value < 0)
    for (char& c : digits) c = c == '0' ? '1' : '0';
  if (digits.size() < bits) digits.insert(0, bits - digits.size(), value < 0 ? '1' : '0');
  return (value < 0 ? "0b1 " : "0b0 ") + digits;
}

}  // namespace detail

// Adds the behaviour of the value (an int or a str) to an Enum class.
template <class Base>
class ValueEnum : public Base {
 public:
  bool py_acts_as_value() const override { return true; }

  Str py_str() override { return str(this->value); }
  Str py_format(const Str& spec) override { return len(spec) == 0 ? this->py_str() : format(this->value, spec); }
  Int py_hash() override { return hash(this->value); }
  bool py_bool() override { return truthy(this->value); }
  Int py_len() override { return len(this->value); }
  Int py_int() override { return int_(this->value); }
  bool py_index(Int& index) override {
    if (!this->value.is_int() && !this->value.is_bool()) return false;
    return index = this->value.as_int(), true;
  }
  double py_float() override { return float_(this->value); }
  bool py_eq(const Any& other) override { return eq(this->value, detail::enum_plain(other)); }
  bool py_lt(const Any& other) override { return lt(this->value, detail::enum_plain(other)); }
  bool py_le(const Any& other) override { return le(this->value, detail::enum_plain(other)); }
  bool py_gt(const Any& other) override { return gt(this->value, detail::enum_plain(other)); }
  bool py_ge(const Any& other) override { return ge(this->value, detail::enum_plain(other)); }
  bool py_contains(const Any& item) override { return contains(this->value, detail::enum_plain(item)); }
  Any py_getitem(const Any& key) override { return this->value.getitem(key); }
  Iter<Any> py_iter() override { return Iter<Any>(this->value); }
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override {
    return this->value.call_method_args(name, args);
  }
  [[gnu::cold]] bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override {
    const Any x = detail::enum_plain(other);
    if (this->value.is_int() && !detail::is_number(x) && op != BinOp::Mul) return false;  // the message names the enum
    result = reflected ? binop(op, x, this->value) : binop(op, this->value, x);
    return true;
  }
  bool py_unary(UnaryOp op, Any& result) override {
    result = unary(op, this->value);
    return true;
  }
};

class IntEnum : public ValueEnum<Enum> {
 public:
  Str py_type_name() override { return "IntEnum"; }
};

class StrEnum : public ValueEnum<Enum> {
 public:
  Str py_type_name() override { return "StrEnum"; }
};

// class C(int, Enum) and class C(str, Enum): like IntEnum and StrEnum, but
// str() and format() still give "C.NAME".
class IntMixinEnum : public ValueEnum<Enum> {
 public:
  Str py_str() override { return Enum::py_str(); }
  Str py_format(const Str& spec) override { return Enum::py_format(spec); }
};
class StrMixinEnum : public ValueEnum<Enum> {
 public:
  Str py_str() override { return Enum::py_str(); }
  Str py_format(const Str& spec) override { return Enum::py_format(spec); }
};

class Flag : public Enum {
 public:
  Str py_type_name() override { return "Flag"; }
  Str py_str() override;
  Str py_repr() override;
  Int py_hash() override { return hash(value); }
  bool py_bool() override { return truthy(value); }
  Int py_len() override { return int_bit_count(value.as_int()); }
  bool py_contains(const Any& item) override;
  Iter<Any> py_iter() override { return Iter<Any>(py_parts()); }
  [[gnu::cold]] bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override;
  bool py_unary(UnaryOp op, Any& result) override;
};

class IntFlag : public ValueEnum<Flag> {
 public:
  Str py_type_name() override { return "IntFlag"; }
  Int py_len() override { return Flag::py_len(); }
  bool py_contains(const Any& item) override { return Flag::py_contains(item); }
  Iter<Any> py_iter() override { return Flag::py_iter(); }
  [[gnu::cold]] bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override {
    return Flag::py_binop(op, other, reflected, result) ||
           ValueEnum<Flag>::py_binop(op, other, reflected, result);
  }
  bool py_unary(UnaryOp op, Any& result) override {
    return op == UnaryOp::Invert ? Flag::py_unary(op, result) : ValueEnum<Flag>::py_unary(op, result);
  }
};

template <class Self, class V, class Base = Enum>
class EnumOf : public Base {
  static constexpr bool kIsFlag = std::derived_from<Base, Flag>;

 public:
  V value{};  // Enum::value, statically typed

  // ---- Building the class ----
  static Ref<Self> py_member(const char* name, V value) {
    Registry& r = registry();
    for (const auto& entry : r.names) {
      if (!eq(entry.second->value, value)) continue;
      const Ref<Self> original = entry.second;
      r.names.emplace_back(name, original);  // an alias
      return original;
    }
    Ref<Self> member = create(name, value);
    if constexpr (requires { &Self::__init__; }) call_init(*member, &Self::__init__, value);
    r.names.emplace_back(name, member);
    if constexpr (kIsFlag) {
      // Combinations are only names for their parts, not members of their own.
      const Int bits = cast<Int>(value);
      if (int_bit_count(bits) == 1) r.mask = r.mask | bits;
      else return member;
    }
    r.members.push_back(member);
    return member;
  }

  // The value auto() stands for.
  static auto py_auto([[maybe_unused]] const char* name) {
    if constexpr (std::derived_from<Base, StrEnum>) {
      return Str(name).lower();
    } else {
      Int last = 0;
      bool first = true;
      for (const auto& [_, member] : registry().names) {
        const Any v(member->value);
        if (!v.is_int() && !v.is_bool()) throw_type_error("unable to sort non-numeric values");
        if (first || v.as_int() > last) last = v.as_int();
        first = false;
      }
      if constexpr (kIsFlag) return first || last == 0 ? Int(1) : lshift(Int(1), int_bit_length(last));
      else return last + 1;
    }
  }

  static void py_check_unique() {
    std::string aliases;
    for (const auto& [name, member] : registry().names)
      if (!eq(name, member->name))
        aliases += (aliases.empty() ? "" : ", ") + name.to_std() + " -> " + member->name.to_std();
    if (!aliases.empty())
      throw_error<ValueError>("duplicate values found in <" + std::string(kIsFlag ? "flag" : "enum") + " '" +
                              class_name() + "'>: " + aliases);
  }

  // ---- Lookup ----
  template <class X>
  static Ref<Self> py_from_value(const X& x) {
    const Any wanted(x);
    if (auto* member = dynamic_cast<Self*>(wanted.object())) return Ref<Self>(member);
    for (const auto& [_, member] : registry().names)
      if (eq(member->value, wanted)) return member;
    if constexpr (kIsFlag) {
      const Any bits = detail::enum_plain(wanted);
      if (bits.is_int() || bits.is_bool()) return combination(bits.as_int());
    }
    if constexpr (requires { Self::_missing_(cast<V>(wanted)); }) {
      if (const Any found(Self::_missing_(cast<V>(wanted))); !found.is_none()) return cast<Ref<Self>>(found);
    } else if constexpr (requires { Self::_missing_(wanted); }) {
      if (const Any found(Self::_missing_(wanted)); !found.is_none()) return cast<Ref<Self>>(found);
    }
    throw_error<ValueError>(repr(wanted).to_std() + " is not a valid " + class_name());
  }

  static Ref<Self> py_from_name(const Str& name) {
    for (const auto& [known, member] : registry().names)
      if (eq(known, name)) return member;
    throw_key_error(name);
  }

  static List<Ref<Self>> py_members() {
    List<Ref<Self>> out = List<Ref<Self>>::make();
    for (const Ref<Self>& member : registry().members) out.append(member);
    return out;
  }

  static Dict<Str, Ref<Self>> py_members_by_name() {
    Dict<Str, Ref<Self>> out = Dict<Str, Ref<Self>>::make();
    for (const auto& [name, member] : registry().names) out.set(name, member);
    return out;
  }

  template <class X>
  static bool py_contains_value(const X& x) {
    const Any wanted(x);
    if (dynamic_cast<Self*>(wanted.object())) return true;
    for (const auto& [_, member] : registry().names)
      if (eq(member->value, wanted)) return true;
    return false;
  }

  // ---- Flags ----
  Any py_with_value([[maybe_unused]] const Int& bits) override {
    if constexpr (kIsFlag) return combination(bits);
    else return None;
  }
  List<Any> py_parts() override {
    if constexpr (kIsFlag) return List<Any>::make(__iter__());
    else return List<Any>::make();
  }
  List<Ref<Self>> __iter__() const
    requires kIsFlag
  {
    List<Ref<Self>> out = List<Ref<Self>>::make();
    const Int bits = cast<Int>(value);
    for (const Ref<Self>& member : registry().members)
      if (truthy(bits & cast<Int>(member->value))) out.append(member);
    return out;
  }

 private:
  struct Registry {
    std::vector<Ref<Self>> members;                 // in definition order
    std::vector<std::pair<Str, Ref<Self>>> names;   // with aliases
    std::vector<Ref<Self>> combinations;            // nameless Flag values seen so far
    Int mask = 0;                                   // all bits of a Flag class
  };
  static Registry& registry() {
    static Registry r;
    return r;
  }

  static Ref<Self> create(Str name, const V& value) {
    Ref<Self> member(new Self());
    member->name = std::move(name);
    member->value = value;
    static_cast<Enum&>(*member).value = value;
    return member;
  }

  static std::string class_name() {
    const Registry& r = registry();
    return r.names.empty() ? detail::cpp_class_name<Self>() : r.names[0].second->py_type_name().to_std();
  }

  template <class C, class... P>
  static void call_init(Self& member, void (C::*init)(P...), const V& value) {
    const auto pass = [&]<class... A>(const A&... args) {
      static_assert(sizeof...(A) == sizeof...(P), "enum value does not match the parameters of __init__");
      (member.*init)(cast<P>(args)...);
    };
    if constexpr (requires { value.template at<0>(); }) {
      [&]<std::size_t... I>(std::index_sequence<I...>) { pass(value.template at<I>()...); }(
          std::make_index_sequence<V::size()>());
    } else if constexpr (requires { typename V::object_type; value[Int(0)]; }) {  // tuple[T, ...]
      if (value.size() != sizeof...(P)) throw_type_error("enum value does not match the parameters of __init__");
      [&]<std::size_t... I>(std::index_sequence<I...>) { pass(value[Int(I)]...); }(
          std::make_index_sequence<sizeof...(P)>());
    } else {
      pass(value);
    }
  }

  static Ref<Self> combination(Int bits) {
    Registry& r = registry();
    const auto width = static_cast<std::size_t>(int_bit_length(r.mask).to_i64());
    constexpr bool kKeepsUnknown = std::derived_from<Base, IntFlag>;
    const Int all = lshift(Int(1), Int(width)) - 1;
    if constexpr (!kKeepsUnknown) {
      if (bits < -all - 1 || bits > all || truthy((bits < 0 ? all + 1 + bits : bits) & ~r.mask)) {
        const std::size_t shown = std::max(width, static_cast<std::size_t>(int_bit_length(bits).to_i64()));
        throw_error<ValueError>("<flag '" + class_name() + "'> invalid value " + str(bits).to_std() + "\n    given " +
                                detail::enum_bin(bits, shown) + "\n  allowed " + detail::enum_bin(r.mask, shown));
      }
    }
    if (bits < 0) bits = std::max(all + 1, lshift(Int(1), int_bit_length(bits))) + bits;
    for (const auto& [_, member] : r.names)
      if (eq(member->value, bits)) return member;
    for (const Ref<Self>& known : r.combinations)
      if (eq(known->value, bits)) return known;
    std::string name;
    Int unknown = bits;
    for (const Ref<Self>& member : r.members) {
      const Int bit = cast<Int>(member->value);
      if (!truthy(bits & bit)) continue;
      name += (name.empty() ? "" : "|") + member->name.to_std();
      unknown = unknown & ~bit;
    }
    if (truthy(unknown) && !name.empty()) name += "|" + str(unknown).to_std();
    r.combinations.push_back(create(name.empty() ? Str() : Str(name), V(bits)));
    return r.combinations.back();
  }
};

// ---- Behaviour of Enum and Flag ---------------------------------------------------
inline Str Enum::py_str() { return py_type_name() + "." + name; }
inline Str Enum::py_repr() { return "<" + Enum::py_str() + ": " + repr(value) + ">"; }
inline Any Enum::py_getattr(std::string_view attribute) {
  if (attribute == "name" || attribute == "_name_") return name;
  if (attribute == "value" || attribute == "_value_") return value;
  return Object::py_getattr(attribute);
}
inline bool Enum::py_hasattr(std::string_view attribute) {
  return attribute == "name" || attribute == "_name_" || attribute == "value" || attribute == "_value_" ||
         Object::py_hasattr(attribute);
}

inline Str Flag::py_str() {
  return name.is_none() ? py_type_name() + "(" + repr(value) + ")" : Enum::py_str();
}
inline Str Flag::py_repr() {
  return name.is_none() ? "<" + py_type_name() + ": " + repr(value) + ">" : Enum::py_repr();
}
inline bool Flag::py_contains(const Any& item) {
  const auto* other = dynamic_cast<Flag*>(item.object());
  if (!other || typeid(*other) != typeid(*this))
    throw_type_error("unsupported operand type(s) for 'in': '" + type_name_std(item) + "' and '" +
                     py_type_name().to_std() + "'");
  return (value.as_int() & other->value.as_int()) == other->value.as_int();
}
inline bool Flag::py_binop(BinOp op, const Any& other, bool, Any& result) {
  const auto* flag = dynamic_cast<Flag*>(other.object());
  if (flag ? typeid(*flag) != typeid(*this) : !(py_acts_as_value() && other.is_int())) return false;
  const Int a = value.as_int(), b = flag ? flag->value.as_int() : other.as_int();
  if (op == BinOp::Or) result = py_with_value(a | b);
  else if (op == BinOp::And) result = py_with_value(a & b);
  else if (op == BinOp::Xor) result = py_with_value(a ^ b);
  else return false;
  return true;
}
inline bool Flag::py_unary(UnaryOp op, Any& result) {
  if (op != UnaryOp::Invert) return false;
  result = py_with_value(~value.as_int());
  return true;
}

// ---- Statically typed operators -----------------------------------------------------
template <detail::EnumClass<Flag> T>
Ref<T> operator|(const Ref<T>& a, const Ref<T>& b) { return cast<Ref<T>>(a->py_with_value(cast<Int>(a->value) | cast<Int>(b->value))); }
template <detail::EnumClass<Flag> T>
Ref<T> operator&(const Ref<T>& a, const Ref<T>& b) { return cast<Ref<T>>(a->py_with_value(cast<Int>(a->value) & cast<Int>(b->value))); }
template <detail::EnumClass<Flag> T>
Ref<T> operator^(const Ref<T>& a, const Ref<T>& b) { return cast<Ref<T>>(a->py_with_value(cast<Int>(a->value) ^ cast<Int>(b->value))); }
template <detail::EnumClass<Flag> T>
Ref<T> operator~(const Ref<T>& a) { return cast<Ref<T>>(a->py_with_value(~cast<Int>(a->value))); }
template <detail::EnumClass<Flag> T>
Ref<T> invert(const Ref<T>& a) { return ~a; }

namespace detail {
template <class T>
inline constexpr bool is_int_enum = false;
template <class T>
inline constexpr bool is_int_enum<Ref<T>> =
    std::derived_from<T, IntEnum> || std::derived_from<T, IntMixinEnum> || std::derived_from<T, IntFlag>;
template <class T>
inline constexpr bool is_str_enum = false;
template <class T>
inline constexpr bool is_str_enum<Ref<T>> = std::derived_from<T, StrEnum> || std::derived_from<T, StrMixinEnum> ||
                                                std::derived_from<T, StrClass>;

template <class T>
decltype(auto) int_enum_value(const T& x) {
  if constexpr (is_int_enum<T>) return cast<Int>(x->value);
  else return x;
}
// At least one operand is an int-like member, and the other one is a number.
template <class A, class B>
concept IntEnumOperands = (is_int_enum<A> || is_int_enum<B>) && (is_int_enum<A> || Number<A>) &&
                          (is_int_enum<B> || Number<B>);
template <class A, class B>
inline constexpr bool same_flag = false;
template <class T>
inline constexpr bool same_flag<Ref<T>, Ref<T>> = std::derived_from<T, Flag>;
}  // namespace detail

#define PYRT_INT_ENUM_OPERATOR(op)                             \
  template <class A, class B>                                  \
    requires(detail::IntEnumOperands<A, B> && !detail::same_flag<A, B>) \
  auto operator op(const A& a, const B& b) { return detail::int_enum_value(a) op detail::int_enum_value(b); }
PYRT_INT_ENUM_OPERATOR(+)
PYRT_INT_ENUM_OPERATOR(-)
PYRT_INT_ENUM_OPERATOR(*)
PYRT_INT_ENUM_OPERATOR(&)
PYRT_INT_ENUM_OPERATOR(|)
PYRT_INT_ENUM_OPERATOR(^)
#undef PYRT_INT_ENUM_OPERATOR
#define PYRT_INT_ENUM_FUNCTION(name)      \
  template <class A, class B>             \
    requires detail::IntEnumOperands<A, B> \
  auto name(const A& a, const B& b) { return name(detail::int_enum_value(a), detail::int_enum_value(b)); }
PYRT_INT_ENUM_FUNCTION(truediv)
PYRT_INT_ENUM_FUNCTION(floordiv)
PYRT_INT_ENUM_FUNCTION(mod)
PYRT_INT_ENUM_FUNCTION(divmod)
PYRT_INT_ENUM_FUNCTION(pow_)
PYRT_INT_ENUM_FUNCTION(lshift)
PYRT_INT_ENUM_FUNCTION(rshift)
PYRT_INT_ENUM_FUNCTION(eq)
#undef PYRT_INT_ENUM_FUNCTION
// The order too, unless the class has a method of its own for it: sorted() and max() must call that.
#define PYRT_OWN_ORDER(method)                \
  template <class T>                          \
  inline constexpr bool own##method = false;  \
  template <class T>                          \
    requires requires { &T::method; }         \
  inline constexpr bool own##method<Ref<T>> = true;
namespace detail {
PYRT_OWN_ORDER(__lt__)
PYRT_OWN_ORDER(__le__)
PYRT_OWN_ORDER(__gt__)
PYRT_OWN_ORDER(__ge__)
}  // namespace detail
#undef PYRT_OWN_ORDER
#define PYRT_INT_ENUM_ORDER(name, method, reflected)                                                     \
  template <class A, class B>                                                                            \
    requires(detail::IntEnumOperands<A, B> && !detail::own##method<A> &&                                 \
             !(Number<A> && detail::own##reflected<B>))                                                  \
  auto name(const A& a, const B& b) { return name(detail::int_enum_value(a), detail::int_enum_value(b)); }
PYRT_INT_ENUM_ORDER(lt, __lt__, __gt__)
PYRT_INT_ENUM_ORDER(le, __le__, __ge__)
PYRT_INT_ENUM_ORDER(gt, __gt__, __lt__)
PYRT_INT_ENUM_ORDER(ge, __ge__, __le__)
#undef PYRT_INT_ENUM_ORDER
template <class T>
  requires detail::is_int_enum<Ref<T>>
Int neg(const Ref<T>& x) { return -detail::int_enum_value(x); }
template <class T>
  requires detail::is_int_enum<Ref<T>>
Int operator-(const Ref<T>& x) { return neg(x); }

// Members of a plain Enum are equal only to themselves.
template <class T>
  requires(std::derived_from<T, Enum> && !detail::is_int_enum<Ref<T>> && !detail::is_str_enum<Ref<T>> &&
           requires { &T::py_check_unique; } && !requires { &T::__eq__; })
bool eq(const Ref<T>& a, const Ref<T>& b) { return a.get() == b.get(); }

// Members of IntEnum and StrEnum equal their value too, but two members of one class are equal
// only if they are the same one: a name for a value that exists already is that member again.
// This is what a chain of `if op == Op.ADD` runs, so it must not cast and copy the values.
namespace detail {
inline bool any_eq(const Any& a, const Any& b);
template <class T>
concept ValueMember = (std::derived_from<T, IntEnum> || std::derived_from<T, IntMixinEnum> || std::derived_from<T, StrEnum> ||
                       std::derived_from<T, StrMixinEnum>) &&
                      requires { &T::py_check_unique; } && !requires { &T::__eq__; };
}  // namespace detail
template <detail::ValueMember T>
bool eq(const Any& a, const Ref<T>& b) {
  if (const Object* x = a.object(); x && b.get()) {
    if (x == b.get()) return true;
    if (typeid(*x) == typeid(T)) return false;
  }
  return detail::any_eq(a, Any(b));
}
template <detail::ValueMember T>
bool eq(const Ref<T>& a, const Any& b) { return eq(b, a); }
template <detail::ValueMember T>
bool eq(const Ref<T>& a, const Ref<T>& b) { return a.get() == b.get(); }

// ---- py::cast of int-like and str-like members ------------------------------------------
template <class T>
  requires detail::is_int_enum<Ref<T>>
struct CastTraits<Int, Ref<T>> {
  static Int cast(const Ref<T>& x) { return detail::int_enum_value(x); }
};
template <class T>
  requires detail::is_int_enum<Ref<T>>
struct CastTraits<double, Ref<T>> {
  static double cast(const Ref<T>& x) { return py::cast<double>(detail::int_enum_value(x)); }
};
template <class T>
  requires detail::is_str_enum<Ref<T>>
struct CastTraits<Str, Ref<T>> {
  static Str cast(const Ref<T>& x) {
    if constexpr (std::derived_from<T, StrClass>) return x ? static_cast<const StrClass&>(*x)._str_value : Str();
    else return x ? py::cast<Str>(x->value) : Str();
  }
};

namespace detail {
// An enum class used as a value: Color(1), Color["RED"], Color.RED, for c in Color, len(Color).
template <class C>
class EnumType final : public FuncBase {
 public:
  explicit EnumType(FuncMeta m) { meta = std::make_shared<const FuncMeta>(std::move(m)); }
  Str py_type_name() override { return "EnumType"; }
  Str py_repr() override {
    return std::string(std::derived_from<C, Flag> ? "<flag '" : "<enum '") + name().to_std() + "'>";
  }
  Any py_call(const Args& args) override {
    static const FuncMeta kCall{.name = "EnumType.__call__", .params = {"value"}};
    return call_bound<Any(Any)>(kCall, [](const Any& value) { return Any(C::py_from_value(value)); }, args);
  }
  Int py_len() override { return len(C::py_members()); }
  Iter<Any> py_iter() override { return iter(List<Any>::make(C::py_members())); }
  bool py_contains(const Any& item) override { return C::py_contains_value(item); }
  Any py_getitem(const Any& key) override {
    if (!key.is_str()) throw_key_error(key);
    return C::py_from_name(key.as_str());
  }
  Any py_getattr(std::string_view attribute) override {
    if (attribute == "__members__") return C::py_members_by_name();
    for (const auto& [known, member] : C::py_members_by_name().items())
      if (known.view() == attribute) return member;
    if (!FuncBase::py_hasattr(attribute))
      throw_error<AttributeError>("type object '" + name().to_std() + "' has no attribute '" + std::string(attribute) + "'");
    return FuncBase::py_getattr(attribute);
  }
  bool py_hasattr(std::string_view attribute) override {
    return attribute == "__members__" || C::py_members_by_name().contains(Str(attribute)) || FuncBase::py_hasattr(attribute);
  }
};
}  // namespace detail
template <class C>
Any enum_type(FuncMeta meta) {
  static const Any type(static_cast<Object*>(new detail::EnumType<C>(std::move(meta))));
  return type;
}

}  // namespace py
