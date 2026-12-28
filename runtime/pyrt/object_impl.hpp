// Default behaviour of Object: that of a plain Python object without any
// special methods.
#pragma once

#include "exceptions.hpp"

namespace py {

namespace detail {

// The name in error messages: CPython says 'datetime.date', but only 'Fraction'.
// Is it an object of the runtime library, and not of a class of the program?
inline bool in_runtime(const Object& o) { return std::string_view(typeid(o).name()).starts_with("N2py"); }
inline std::string type_of(Object& o) {
  const std::string_view module = o.py_module();
  const bool shown = module == "datetime" || module == "decimal" || (module.starts_with("pygame.") && in_runtime(o));
  return (shown ? std::string(module) + "." : "") + o.py_type_name().to_std();
}
[[noreturn]] PYRT_COLD inline void no_support(Object& o, std::string_view what) {
  throw_type_error("'" + type_of(o) + "' object " + std::string(what));
}

// `a < b` without a.__lt__ tries b.__gt__(a) before giving up.  The pair being
// reflected is remembered so that b's own default does not bounce back.
struct Reflection {
  const Object* self;
  const Object* other;
};
inline thread_local Reflection reflecting{};

PYRT_COLD inline bool reflect(Object& self, const Any& other, const char* symbol, const char* mirrored,
                              bool (Object::*method)(const Any&)) {
  const auto fail = [](const std::string& a, const std::string& b, const char* op) {
    throw_type_error(std::string("'") + op + "' not supported between instances of '" + a + "' and '" + b + "'");
  };
  Object* o = other.object();
  if (o && reflecting.self == o && reflecting.other == &self) {  // we are the second try
    reflecting = {};
    fail(type_of(*o), type_of(self), mirrored);
  }
  if (!o) fail(type_of(self), type_name_std(other), symbol);
  struct Restore {
    Reflection saved = reflecting;
    ~Restore() { reflecting = saved; }
  } restore;
  reflecting = {&self, o};
  return (o->*method)(Any(&self));
}

}  // namespace detail

inline bool Object::py_var(std::size_t, Str&, Any&) { throw_type_error("vars() argument must have __dict__ attribute"); }
inline Str Object::py_type_qualname() { return py_type_name(); }
inline Str Object::py_repr() {
  char address[32];
  std::snprintf(address, sizeof address, "0x%012llx",
                static_cast<unsigned long long>(reinterpret_cast<std::uintptr_t>(this)));
  return "<" + std::string(py_module()) + "." + py_type_qualname().to_std() + " object at " + address + ">";
}
inline Str Object::py_str() { return py_repr(); }
inline Str Object::py_format(const Str& spec) {
  if (!spec.view().empty())
    throw_type_error("unsupported format string passed to " + detail::type_of(*this) + ".__format__");
  return py_str();
}
inline bool Object::py_bool() { return true; }
inline Int Object::py_len() { throw_type_error("object of type '" + detail::type_of(*this) + "' has no len()"); }
inline Int Object::py_hash() {
  return static_cast<std::int64_t>(std::rotr(static_cast<std::uint64_t>(reinterpret_cast<std::uintptr_t>(this)), 4) >> 1);
}
inline bool Object::py_eq(const Any& other) { return other.object() == this; }
inline bool Object::py_lt(const Any& other) { return detail::reflect(*this, other, "<", ">", &Object::py_gt); }
inline bool Object::py_le(const Any& other) { return detail::reflect(*this, other, "<=", ">=", &Object::py_ge); }
inline bool Object::py_gt(const Any& other) { return detail::reflect(*this, other, ">", "<", &Object::py_lt); }
inline bool Object::py_ge(const Any& other) { return detail::reflect(*this, other, ">=", "<=", &Object::py_le); }
inline bool Object::py_contains(const Any& item) {
  for (Any x : py_iter())
    if (is_(x, item) || eq(x, item)) return true;
  return false;
}
inline Any Object::py_getitem(const Any&) { detail::no_support(*this, "is not subscriptable"); }
inline void Object::py_setitem(const Any&, const Any&) { detail::no_support(*this, "does not support item assignment"); }
inline void Object::py_delitem(const Any&) { detail::no_support(*this, "doesn't support item deletion"); }
inline Iter<Any> Object::py_iter() { detail::no_support(*this, "is not iterable"); }
inline Any Object::py_next() { detail::no_support(*this, "is not an iterator"); }
inline Any Object::py_call(const Args&) { detail::no_support(*this, "is not callable"); }
inline Any Object::py_call_method(std::string_view name, const Args& args) {
  if (name.starts_with("__") && args.pos.size() <= 1) {  // the protocol, called by name
    if (args.pos.empty()) {
      if (name == "__str__") return py_str();
      if (name == "__repr__") return py_repr();
      if (name == "__len__") return py_len();
      if (name == "__hash__") return py_hash();
      if (name == "__iter__") return py_iter();
      if (name == "__next__") return py_next();
      if (name == "__enter__") return py_enter();
    } else {
      if (name == "__eq__") return py_eq(args.pos[0]);
      if (name == "__contains__") return py_contains(args.pos[0]);
      if (name == "__getitem__") return py_getitem(args.pos[0]);
      if (name == "__format__") return py_format(cast<Str>(args.pos[0]));
    }
  }
  const Any value = py_getattr(name);  // a callable stored in an attribute
  if (detail::in_runtime(*this))
    if (auto* f = dynamic_cast<FuncBase*>(value.object()); f && f->self == this && f->bound_name() == name)
      detail::no_method(detail::type_of(*this), name);
  return value.call_args(args);
}
// An object that the translator thought no Any could hold is asked for one of its attributes.
inline void unreachable(const char* cls, std::string_view name, std::initializer_list<std::string_view> names) {
  for (std::string_view n : names)
    if (n == name)
      throw_error<SystemError>("PyToCPP did not expect a dynamic use of " + std::string(cls) + "." + std::string(name) + " (please report it)");
}
inline Any Object::py_getattr(std::string_view name) {
  if (detail::in_runtime(*this)) return detail::type_attribute(Any(this), detail::type_of(*this), name);
  throw_attribute_error(detail::type_of(*this), name);
}
inline void Object::py_setattr(std::string_view name, const Any&) { throw_attribute_error(detail::type_of(*this), name); }
inline bool Object::py_hasattr(std::string_view name) {
  if (detail::type_has(detail::in_runtime(*this) ? detail::type_of(*this) : "", name)) return true;
  try {
    py_getattr(name);
    return true;
  } catch (const Raised& e) {
    if (!e.is<AttributeError>()) throw;
    return false;
  }
}
inline bool Object::py_binop(BinOp, const Any&, bool, Any&) { return false; }
inline bool Object::py_unary(UnaryOp, Any&) { return false; }
inline bool Object::py_ibinop(BinOp, const Any&, Any&) { return false; }
inline Int Object::py_int() {
  throw_type_error("int() argument must be a string, a bytes-like object or a real number, not '" +
                   detail::type_of(*this) + "'");
}
inline double Object::py_float() {
  throw_type_error("float() argument must be a string or a real number, not '" + detail::type_of(*this) + "'");
}
inline Any Object::py_enter() {
  detail::no_support(*this, "does not support the context manager protocol");
}
inline bool Object::py_exit(const Any&, const Any&, const Any&) {
  detail::no_support(*this, "does not support the context manager protocol");
}

namespace detail {
class PlainObject final : public Object {
 public:
  Str py_type_name() override { return "object"; }
  std::string_view py_module() override { return "builtins"; }
  Str py_repr() override {
    std::string s = Object::py_repr().to_std();
    return "<" + s.substr(s.find('.') + 1);  // <object object at 0x...>
  }
};
}  // namespace detail
inline Ref<Object> object() { return make<detail::PlainObject>(); }

inline Ref<Object> Object::py_copy(CopyMemo*) {
  throw_type_error("cannot pickle '" + py_type_name().to_std() + "' object");
}

}  // namespace py
