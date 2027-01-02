// Func objects and dynamic argument binding.
#pragma once

#include "ops_impl.hpp"

namespace py {

namespace detail {

class RequiredMarker final : public Object {
 public:
  Str py_type_name() override { return "required"; }
};

// Arguments sorted into parameters.
struct Binding {
  std::vector<Any> fixed;   // one per named parameter
  std::vector<Any> extra;   // *args
  std::vector<std::pair<Str, Any>> extra_kw;  // **kwargs
};

inline std::string quoted_list(const std::vector<std::string>& names) {  // 'a', 'b', and 'c'
  std::string s;
  for (std::size_t i = 0; i < names.size(); ++i) {
    if (i > 0) s += names.size() == 2 ? " and " : i + 1 == names.size() ? ", and " : ", ";
    s += "'" + names[i] + "'";
  }
  return s;
}

inline Binding bind_arguments(const FuncMeta& meta, const Args& args, std::size_t count) {
  static const Any required = FuncMeta::required();
  const bool constructor = meta.type && std::string_view(meta.module) != "builtins";
  const auto f = [&] { return std::string(meta.name) + (constructor ? ".__init__()" : "()"); };
  const std::size_t positional = count - static_cast<std::size_t>(meta.kwonly);
  const auto name = [&](std::size_t i) { return i < meta.params.size() ? std::string(meta.params[i]) : "arg" + std::to_string(i + 1); };
  Binding b;
  b.fixed.assign(count, required);
  const auto is_set = [&](std::size_t i) { return b.fixed[i].object() != required.object(); };
  for (std::size_t i = 0; i < args.pos.size(); ++i) (i < positional ? b.fixed[i] : b.extra.emplace_back()) = args.pos[i];
  std::size_t kwonly_given = 0;
  for (const auto& [key, value] : args.kw) {
    std::size_t i = 0;
    while (i < count && (i < meta.params.size() ? key.view() != meta.params[i] : key.view() != name(i))) ++i;
    if (i < count) {
      if (is_set(i)) throw_type_error(f() + " got multiple values for argument '" + key.to_std() + "'");
      b.fixed[i] = value;
      kwonly_given += i >= positional;
    } else if (meta.kwargs) {
      b.extra_kw.emplace_back(key, value);
    } else {
      throw_type_error(f() + " got an unexpected keyword argument '" + key.to_std() + "'");
    }
  }
  const std::size_t first_default = count - std::min(count, meta.defaults.size());
  const auto fallback = [&](std::size_t i) { return i < first_default ? required : meta.defaults[i - first_default]; };
  if (!b.extra.empty() && !meta.varargs) {
    const std::size_t self = meta.method || constructor ? 1 : 0, given = args.pos.size() + self, most = positional + self;
    std::size_t least = self;
    for (std::size_t i = 0; i < positional; ++i) least += fallback(i).object() == required.object();
    const auto plural = [](std::size_t n) { return n == 1 ? std::string() : std::string("s"); };
    std::string text = f() + " takes " + (least < most ? "from " + std::to_string(least) + " to " : std::string()) +
                       std::to_string(most) + " positional argument" + (least < most ? "s" : plural(most)) + " but " + std::to_string(given);
    if (kwonly_given)
      text += " positional argument" + plural(given) + " (and " + std::to_string(kwonly_given) + " keyword-only argument" + plural(kwonly_given) + ")";
    throw_type_error(text + (given == 1 && !kwonly_given ? " was given" : " were given"));
  }
  for (const bool kwonly : {false, true}) {
    std::vector<std::string> missing;
    for (std::size_t i = kwonly ? positional : 0; i < (kwonly ? count : positional); ++i) {
      if (is_set(i)) continue;
      b.fixed[i] = fallback(i);
      if (!is_set(i)) missing.push_back(name(i));
    }
    if (!missing.empty())
      throw_type_error(f() + " missing " + std::to_string(missing.size()) + " required " + (kwonly ? "keyword-only" : "positional") +
                       " argument" + (missing.size() == 1 ? "" : "s") + ": " + quoted_list(missing));
  }
  return b;
}

template <class T>
struct Rest {  // conversion of *args and **kwargs; other types never receive them
  static T take(const Binding&) { throw_type_error("bad FuncMeta: no such parameter"); }
};
template <class T>
struct Rest<VTuple<T>> {
  static VTuple<T> take(const Binding& b) {
    std::vector<T> items;
    for (const Any& x : b.extra) items.push_back(cast<T>(x));
    return VTuple<T>::from(std::move(items));
  }
};
template <class K, class T>
  requires(std::same_as<K, Str> || std::same_as<K, Any>)
struct Rest<Dict<K, T>> {
  static Dict<K, T> take(const Binding& b) {
    auto d = Dict<K, T>::make();
    for (const auto& [key, value] : b.extra_kw) d.set(K(key), cast<T>(value));
    return d;
  }
};

// Is there a default for each of the parameters from `given` on?
inline bool has_defaults(const FuncMeta& meta, std::size_t given, std::size_t count) {
  if (given >= count) return true;
  if (count - given > meta.defaults.size() || meta.defaults.size() > count) return false;
  for (std::size_t i = given; i < count; ++i)
    if (meta.defaults[i + meta.defaults.size() - count].object() == FuncMeta::required().object()) return false;
  return true;
}

// Finds the value of each parameter, with some given by name.  False for everything unusual and
// every mistake: bind_arguments() does those, with their messages.
inline bool find_arguments(const FuncMeta& meta, const Args& args, const Any** found, std::size_t count) {
  const std::size_t given = args.pos.size();
  if (meta.params.size() < count || given + static_cast<std::size_t>(meta.kwonly) > count || meta.defaults.size() > count) return false;
  for (std::size_t i = 0; i < given; ++i) found[i] = &args.pos[i];
  for (const auto& [key, value] : args.kw) {
    const std::string_view name = key.view();
    std::size_t i = given;  // a name before that is given twice
    while (i < count && name != meta.params[i]) ++i;
    if (i == count || found[i]) return false;
    found[i] = &value;
  }
  const Object* const required = FuncMeta::required().object();
  const std::size_t first_default = count - meta.defaults.size();
  for (std::size_t i = given; i < count; ++i) {
    if (found[i]) continue;
    if (i < first_default || meta.defaults[i - first_default].object() == required) return false;
    found[i] = &meta.defaults[i - first_default];
  }
  return true;
}

template <class Sig>
struct Caller;
template <class R, class... A>
struct Caller<R(A...)> {
  template <class T>
  static T take(const Binding& b, std::size_t i) {
    if (i < b.fixed.size()) return cast<T>(b.fixed[i]);
    return Rest<T>::take(b);
  }
  template <class F>
  static Any call(const FuncMeta& meta, F&& f, const Args& args) {
    constexpr std::size_t count = sizeof...(A);
    if (const std::size_t given = args.pos.size(); args.kw.empty() && !meta.varargs && !meta.kwargs &&
        given + static_cast<std::size_t>(meta.kwonly) <= count && has_defaults(meta, given, count)) {
      // The usual call: arguments by position, and defaults for the rest.
      [[maybe_unused]] const auto argument = [&](std::size_t i) -> const Any& {
        return i < given ? args.pos[i] : meta.defaults[i + meta.defaults.size() - count];
      };
      return [&]<std::size_t... I>(std::index_sequence<I...>) {
        if constexpr (std::is_void_v<R>) {
          f(cast<std::remove_cvref_t<A>>(argument(I))...);
          return Any();
        } else {
          return Any(f(cast<std::remove_cvref_t<A>>(argument(I))...));
        }
      }(std::index_sequence_for<A...>());
    }
    if constexpr (count > 0) {
      const Any* found[count] = {};
      if (!args.kw.empty() && !meta.varargs && !meta.kwargs && find_arguments(meta, args, found, count)) {
        return [&]<std::size_t... I>(std::index_sequence<I...>) {
          if constexpr (std::is_void_v<R>) {
            f(cast<std::remove_cvref_t<A>>(*found[I])...);
            return Any();
          } else {
            return Any(f(cast<std::remove_cvref_t<A>>(*found[I])...));
          }
        }(std::index_sequence_for<A...>());
      }
    }
    const Binding b = bind_arguments(meta, args, sizeof...(A) - meta.varargs - meta.kwargs);
    return [&]<std::size_t... I>(std::index_sequence<I...>) {
      if constexpr (std::is_void_v<R>) {
        f(take<std::remove_cvref_t<A>>(b, I)...);
        return Any();
      } else {
        return Any(f(take<std::remove_cvref_t<A>>(b, I)...));
      }
    }(std::index_sequence_for<A...>());
  }
};

template <class F, class Sig>
class FuncImpl;
template <class F, class R, class... A>
class FuncImpl<F, R(A...)> final : public FuncObj<R(A...)> {
 public:
  explicit FuncImpl(F f) : f_(std::move(f)) {
    if constexpr (std::is_pointer_v<F>) this->identity = reinterpret_cast<const void*>(f_);
    else if constexpr (requires { f_.identity(); }) this->identity = f_.identity();
  }
  R invoke(A... args) override {
    using Q = std::invoke_result_t<F&, A...>;
    if constexpr (std::is_void_v<R>) {
      f_(std::forward<A>(args)...);
    } else if constexpr (std::is_void_v<Q>) {
      f_(std::forward<A>(args)...);
      return cast<R>(None);
    } else {
      return cast<R>(f_(std::forward<A>(args)...));
    }
  }

 private:
  F f_;
};

}  // namespace detail

inline Any FuncMeta::required() {
  static const Any marker(static_cast<Object*>(new detail::RequiredMarker));
  return marker;
}

inline Any FuncMeta::computed() {
  static const Any marker(static_cast<Object*>(new detail::RequiredMarker));
  return marker;
}
template <class T, class F>
T given(const Any& argument, F&& make_default) {
  if (left_out(argument)) return to_value<T>(make_default());
  return cast<T>(argument);
}

// type(x) as a value.  It knows an object of the class instead of the class.
class TypeOf final : public Object {
 public:
  Any sample;
  explicit TypeOf(Any x) : sample(std::move(x)) {}
  Str py_type_name() override { return "type"; }
  bool py_eq(const Any& other) override {
    if (!other.is_object()) return false;
    if (const auto* t = dynamic_cast<const TypeOf*>(other.object())) return same_type(sample, t->sample);
    const ClassTag* tag = other.object()->py_class();
    return tag && tag->exactly(sample);
  }
  Int py_hash() override { return hash(type_name(sample)); }
  std::string module() const {
    if (!sample.is_object() || sample.is_none()) return "builtins";
    Object* o = sample.object();
    const std::string found(o->py_module()), name = type_name(sample).to_std();
    if (found != "__main__") return found;
    for (const char* n : {"Counter", "OrderedDict", "defaultdict", "deque"})
      if (name == n && (name == "deque" || o->py_is_dict())) return "collections";
    for (const char* n : {"list", "tuple", "set", "frozenset", "dict", "range", "function", "type", "generator", "bytes", "bytearray"})
      if (name == n) return "builtins";
    return found;
  }
  Str py_repr() override {
    const std::string module = this->module();
    return "<class '" + (module == "builtins" ? "" : module + ".") + type_qualname(sample).to_std() + "'>";
  }
  bool py_hasattr(std::string_view name) override { return name == "__name__" || name == "__qualname__" || name == "__module__" || name == "__call__"; }
  Any py_getattr(std::string_view name) override {
    if (name == "__name__") return type_name(sample);
    if (name == "__qualname__") return type_qualname(sample);
    if (name == "__module__") return Str(module());
    throw_error<AttributeError>("type object '" + type_name(sample).to_std() + "' has no attribute '" + std::string(name) + "' (PyToCPP: type(x) as a value knows only its name)");
  }
  Any py_call(const Args& args) override {
    if (args.pos.size() == 1 && args.kw.empty() && !sample.is_object()) {
      if (sample.is_bool()) return bool_(args.pos[0]);
      if (sample.is_int()) return int_(args.pos[0]);
      if (sample.is_float()) return float_(args.pos[0]);
      if (sample.is_str()) return str(args.pos[0]);
    }
    throw_error<NotImplementedError>("PyToCPP: a new '" + type_name(sample).to_std() + "' cannot be made with type(x) held in a variable");
  }
};
template <class T>
Any type_of(const T& x) {
  return Any(Ref<Object>(new TypeOf(Any(x))));
}

inline Str FuncBase::name() const {
  if (!meta) return "<lambda>";
  const std::string_view full(meta->name);
  return full.substr(full.rfind('.') + 1);  // npos + 1 == 0
}
inline Str FuncBase::qualname() const { return meta ? meta->name : "<lambda>"; }
inline const ClassTag* FuncBase::py_class() { return meta ? meta->type : nullptr; }
inline Str FuncBase::py_type_name() { return py_class() ? "type" : "function"; }
inline const void* FuncBase::py_identity() {
  if (const ClassTag* c = py_class()) return c;
  return identity ? identity : static_cast<const Object*>(this);
}
inline std::string_view FuncBase::bound_name() const {
  if (!meta) return "";
  const std::string_view full(meta->name);
  return full.substr(full.rfind('.') + 1);
}
inline bool FuncBase::py_eq(const Any& other) {
  if (!other.is_object()) return false;
  if (const auto* t = dynamic_cast<const TypeOf*>(other.object())) return py_class() && py_class()->exactly(t->sample);
  if (detail::same_object(this, other.object())) return true;
  const auto* f = self ? dynamic_cast<const FuncBase*>(other.object()) : nullptr;
  return f && f->self == self && f->bound_name() == bound_name();
}
inline Int FuncBase::py_hash() {
  if (py_class()) return hash(name());                       // the same as of type(x)
  const std::size_t h = self ? std::hash<const void*>()(self) ^ std::hash<std::string_view>()(bound_name())
                             : std::hash<const void*>()(py_identity());
  return static_cast<std::int64_t>(h >> 4);
}
inline Str FuncBase::py_repr() {
  if (py_class()) {
    const std::string module(meta->module);
    return "<class '" + (module == "builtins" ? "" : module + ".") + meta->name + "'>";
  }
  char address[32];
  std::snprintf(address, sizeof address, " at 0x%012llx>", static_cast<unsigned long long>(reinterpret_cast<std::uintptr_t>(py_identity())));
  return "<function " + std::string(meta ? meta->name : "<lambda>") + address;
}
inline Any FuncBase::py_getattr(std::string_view attribute) {
  if (attribute == "__name__") return name();
  if (attribute == "__qualname__") return meta ? meta->name : "<lambda>";
  if (const ClassTag* c = py_class()) {
    Any value;
    if (c->attribute(attribute, value)) return value;
    throw_error<AttributeError>("type object '" + name().to_std() + "' has no attribute '" + std::string(attribute) + "'");
  }
  return Object::py_getattr(attribute);
}
inline Any FuncBase::py_call_method(std::string_view method, const Args& args) {
  if (py_class() && !method.starts_with("__")) return py_getattr(method).call_args(args);
  return Object::py_call_method(method, args);
}
inline bool FuncBase::py_hasattr(std::string_view attribute) {
  if (attribute == "__name__" || attribute == "__qualname__" || attribute == "__call__") return true;
  Any value;
  return py_class() && py_class()->attribute(attribute, value);
}

namespace detail {
template <class T>
struct ClassTests {
  static bool is(const Any& x) { return x.is<T>(); }
  static bool exactly(const Any& x) {
    if constexpr (requires { T::py_name; }) return x.is<T>() && eq(type_name(x), Str(T::py_name));
    else if constexpr (std::same_as<T, Str>) return x.is_str();
    else return x.is<T>() && eq(type_name(x), type_name(T()));
  }
  static bool is_exception() { return false; }
  static bool attribute(std::string_view, Any&) { return false; }
};
template <class C>
struct ClassTests<Ref<C>> {
  static bool is(const Any& x) { return x.is<Ref<C>>(); }
  static bool exactly(const Any& x) {
    const Object* o = x.object();
    return o && typeid(*o) == typeid(C);
  }
  static bool is_exception() { return std::derived_from<C, BaseException>; }
  static bool attribute(std::string_view name, Any& value) {
    if constexpr (requires { C::py_class_attribute(name, value); }) return C::py_class_attribute(name, value);
    else return false;
  }
};
}  // namespace detail
template <class T>
inline const ClassTag class_tag{&detail::ClassTests<T>::is, &detail::ClassTests<T>::exactly, &detail::ClassTests<T>::is_exception,
                                    &detail::ClassTests<T>::attribute};

namespace detail {
template <class Test, class Fail>
bool any_class(const Any& classes, const Test& test, const Fail& fail) {
  if (classes.is_object()) {
    if (const ClassTag* c = classes.object()->py_class()) return test(*c);
    if (auto* t = object_cast<VTupleObj<Any>>(classes.object())) {
      for (const Any& item : t->items)
        if (any_class(item, test, fail)) return true;
      return false;
    }
    if (eq(type_name(classes), Str("type"))) throw_error<NotImplementedError>("type(x) held in a variable cannot be used as a class");
  }
  fail();
  return false;
}
}  // namespace detail
template <class T>
bool is_value(const Any& x) {
  return x.is<T>() || (x.is_object() && detail::enum_plain(x).template is<T>());
}
inline bool is_instance(const Any& x, const Any& classes) {
  return detail::any_class(classes, [&](const ClassTag& c) { return c.is(x) || (x.is_object() && c.is(detail::enum_plain(x))); },
                           [] { throw_type_error("isinstance() arg 2 must be a type, a tuple of types, or a union"); });
}
inline bool type_is(const Any& x, const Any& c) {
  const ClassTag* tag = c.is_object() ? c.object()->py_class() : nullptr;
  return tag && tag->exactly(x);
}
inline bool catches(const Raised& error, const Any& classes) {
  const auto fail = [] { throw_type_error("catching classes that do not inherit from BaseException is not allowed"); };
  const Any e(error.exc());
  // Python looks at every class before it compares.
  detail::any_class(classes, [&](const ClassTag& c) { if (!c.is_exception()) fail(); return false; }, fail);
  return detail::any_class(classes, [&](const ClassTag& c) { return c.is(e); }, fail);
}

template <class Sig, class F>
Any call_bound(const FuncMeta& meta, F&& f, const Args& args) {
  return detail::Caller<Sig>::call(meta, std::forward<F>(f), args);
}
template <class R, class... A>
Any FuncObj<R(A...)>::py_call(const Args& args) {
  if (meta && !meta->whole.is_none()) return meta->whole.call_args(args);
  static const FuncMeta plain;
  return call_bound<R(A...)>(meta ? *meta : plain, [this](auto&&... a) -> R { return invoke(std::forward<decltype(a)>(a)...); }, args);
}
template <class R, class... A>
template <class F>
  requires(!PyValue<F> && std::invocable<std::decay_t<F>&, A...>)
Func<R(A...)>::Func(F&& f) : p_(new detail::FuncImpl<std::decay_t<F>, R(A...)>(std::forward<F>(f))) {}

template <class Sig, class F>
Func<Sig> func(F&& f, FuncMeta meta) {
  Func<Sig> r(std::forward<F>(f));
  if (meta.same) r.get()->identity = meta.same;
  r.get()->meta = std::make_shared<const FuncMeta>(std::move(meta));
  return r;
}
template <class Sig, class T, class F>
Func<Sig> bound(T self, F f, FuncMeta meta) {
  const void* object = nullptr;
  if constexpr (requires { self.get(); }) object = static_cast<const Object*>(self.get());
  Func<Sig> r = func<Sig>([self = std::move(self), f = std::move(f)](auto&&... args) -> decltype(auto) {
    return f(self, std::forward<decltype(args)>(args)...);
  }, std::move(meta));
  r.get()->self = object;
  return r;
}
template <class F>
Identified<F>::Identified(F f) : f_(std::move(f)), token_(object()) {}

namespace detail {
// `to` calls `from` with other types, and is the same function.
template <class To>
To same_function(To to, Object* from) {
  if (const auto* f = dynamic_cast<const FuncBase*>(from)) {
    to.get()->meta = f->meta;
    to.get()->identity = from->py_identity();
    to.get()->self = f->self;
  }
  return to;
}
}  // namespace detail

// Any callable object can serve as a Func: calls are converted.
template <class R, class... A>
struct AnyTraits<Func<R(A...)>> {
  using F = Func<R(A...)>;
  static Any box(const F& f) { return Any(static_cast<Object*>(f.get())); }
  static bool is(const Any& a) { return callable(a); }
  static F unbox(const Any& a) {
    if (a.is_none()) return {};
    if (auto* p = dynamic_cast<typename F::object_type*>(a.object())) return F(p);
    if (!a.is_object()) detail::no_support(a, "is not callable");
    return detail::same_function(F([a](A... args) -> R {
      if constexpr (std::is_void_v<R>) a.call(Any(args)...);
      else return cast<R>(a.call(Any(args)...));
    }), a.object());
  }
};
template <class R, class... A, class Q, class... B>
  requires(sizeof...(A) == sizeof...(B))
struct CastTraits<Func<R(A...)>, Func<Q(B...)>> {
  static Func<R(A...)> cast(const Func<Q(B...)>& f) {
    if (f.is_none()) return {};
    Func<R(A...)> r([f](A... args) -> R {
      if constexpr (std::is_void_v<R>) f(py::cast<B>(std::forward<A>(args))...);
      else if constexpr (std::is_void_v<Q>) return f(py::cast<B>(std::forward<A>(args))...), py::cast<R>(None);
      else return py::cast<R>(f(py::cast<B>(std::forward<A>(args))...));
    });
    return detail::same_function(std::move(r), f.get());
  }
};
// Another number of arguments: only classes and functions with defaults allow that.
template <class R, class... A, class Q, class... B>
  requires(sizeof...(A) != sizeof...(B))
struct CastTraits<Func<R(A...)>, Func<Q(B...)>> {
  static Func<R(A...)> cast(const Func<Q(B...)>& f) { return AnyTraits<Func<R(A...)>>::unbox(Any(f)); }
};

}  // namespace py
