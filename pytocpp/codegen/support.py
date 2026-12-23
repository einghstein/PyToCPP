"""Small C++ helpers that generated files carry themselves, only when they use them."""
from __future__ import annotations

_CLASS_VALUE = """// A class used as a value: the first argument of __exit__.
class ClassValue : public py::Object {
public:
    py::Str name;
    explicit ClassValue(py::Str n) : name(n) {}
    py::Str py_type_name() override { return "type"; }
    py::Str py_repr() override { return py::fmt("<class '{}'>", name); }
    bool py_hasattr(std::string_view attr) override {
        return attr == "__name__" || attr == "__qualname__";
    }
    py::Any py_getattr(std::string_view attr) override {
        return hasattr_name(attr) ? py::Any(name) : py::Object::py_getattr(attr);
    }

private:
    static bool hasattr_name(std::string_view attr) {
        return attr == "__name__" || attr == "__qualname__";
    }
};

inline py::Any type_of(const py::Any& x) {
    if (py::is_none(x)) return py::None;
    return py::Any(py::Ref<ClassValue>(new ClassValue(py::type_name(x))));
}"""

_UNPACK = """// a, b = iterable
template <std::size_t N, class X>
auto unpack(const X& iterable) {
    using T = py::elem_t<const X>;
    auto items = py::List<T>::make();
    for (auto&& item : iterable) {
        if (std::size_t(items.size()) == N)
            py::throw_error<py::ValueError>(
                "too many values to unpack (expected " + std::to_string(N) + ")");
        items.append(item);
    }
    if (std::size_t(items.size()) < N)
        py::throw_error<py::ValueError>("not enough values to unpack (expected " +
            std::to_string(N) + ", got " + std::to_string(items.size()) + ")");
    return [&]<std::size_t... I>(std::index_sequence<I...>) {
        return py::Tuple<std::remove_cvref_t<decltype((void(I), std::declval<T>()))>...>{items[I]...};
    }(std::make_index_sequence<N>());
}"""

_UNPACK_STAR = """// first, *rest, last = iterable
template <std::size_t Before, std::size_t After, class X>
auto unpack_star(const X& iterable) {
    using T = py::elem_t<const X>;
    auto items = py::List<T>::make(iterable);
    const std::size_t size = items.size();
    if (size < Before + After)
        py::throw_error<py::ValueError>("not enough values to unpack (expected at least " +
            std::to_string(Before + After) + ", got " + std::to_string(size) + ")");
    return [&]<std::size_t... I, std::size_t... J>(std::index_sequence<I...>,
                                                   std::index_sequence<J...>) {
        return py::Tuple<std::remove_cvref_t<decltype((void(I), std::declval<T>()))>..., py::List<T>,
                         std::remove_cvref_t<decltype((void(J), std::declval<T>()))>...>{
            items[I]..., items.slice(Before, size - After), items[size - After + J]...};
    }(std::make_index_sequence<Before>(), std::make_index_sequence<After>());
}"""

_EXIT_CONTEXT = """// Leaves a @contextmanager generator; true when it swallowed the exception.
template <class T>
bool exit_context(const py::Iter<T>& generator, const py::Any& exc) {
    if (py::is_none(exc)) {
        bool stopped = false;
        try {
            py::next(generator);
        } catch (const py::Raised& error) {
            if (!error.is<py::StopIteration>()) throw;
            stopped = true;
        }
        if (!stopped) py::throw_error<py::RuntimeError>("generator didn't stop");
        return false;
    }
    try {
        generator.throw_(py::cast<py::Ref<py::BaseException>>(exc));
    } catch (const py::Raised& error) {
        if (error.is<py::StopIteration>()) return true;
        if (error.exc().get() == exc.object()) return false;
        throw;
    }
    py::throw_error<py::RuntimeError>("generator didn't stop after throw()");
}"""

_AS_PLAIN = """// dataclasses.asdict() for a field: copies containers, turns dataclasses into dicts.
inline py::Any as_plain(const py::Any& x);
template <class T> py::Any as_plain(const py::List<T>& x);
template <class K, class V> py::Any as_plain(const py::Dict<K, V>& x);
template <class T> py::Any as_plain(const py::List<T>& x) {
    auto items = py::List<py::Any>::make();
    for (const auto& item : x) items.append(as_plain(item));
    return items;
}
template <class K, class V> py::Any as_plain(const py::Dict<K, V>& x) {
    auto items = py::Dict<py::Any, py::Any>::make();
    for (const auto& key : x) items.set(as_plain(py::Any(key)), as_plain(x[key]));
    return items;
}
inline py::Any as_plain(const py::Any& x) {
    if (x.is<py::List<py::Any>>() || x.is<py::VTuple<py::Any>>()) {
        auto items = py::List<py::Any>::make();
        for (py::Any item : x) items.append(as_plain(item));
        if (x.is<py::List<py::Any>>()) return items;
        return py::VTuple<py::Any>::make(items);
    }
    if (x.is<py::Dict<py::Any, py::Any>>()) {
        auto items = py::Dict<py::Any, py::Any>::make();
        for (py::Any key : x) items.set(as_plain(key), as_plain(x.getitem(key)));
        return items;
    }
    return x.hasattr("__asdict__") ? x.getattr("__asdict__") : x;
}"""

_INTERN = """// A name for FuncMeta that is only known at run time (functools.wraps).
inline const char* intern(const py::Str& name) {
    static std::set<std::string> names;
    return names.insert(name.to_std()).first->c_str();
}"""

NAMESPACE = "pygen"
HELPERS = {"type_of": _CLASS_VALUE, "unpack": _UNPACK, "unpack_star": _UNPACK_STAR,
           "exit_context": _EXIT_CONTEXT, "as_plain": _AS_PLAIN,
           "intern": _INTERN}


def support_code(used: set[str]) -> list[str]:
    """The helpers in ``used`` inside their namespace."""
    if not used:
        return []
    lines = [f"namespace {NAMESPACE} {{", ""]
    for name, text in HELPERS.items():
        if name in used:
            lines += [*text.split("\n"), ""]
    return [*lines, f"}}  // namespace {NAMESPACE}"]
