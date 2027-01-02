"""Small C++ helpers that generated files carry themselves, only when they use them."""
from __future__ import annotations

_CLASS_VALUE = """// A class used as a value: the first argument of __exit__.
class ClassValue : public py::Object {
public:
    py::Str name, qualname;
    explicit ClassValue(const py::Any& x) : name(py::type_name(x)), qualname(py::type_qualname(x)) {}
    py::Str py_type_name() override { return "type"; }
    py::Str py_repr() override { return py::fmt("<class '{}'>", qualname); }
    bool py_hasattr(std::string_view attr) override {
        return attr == "__name__" || attr == "__qualname__";
    }
    py::Any py_getattr(std::string_view attr) override {
        if (!hasattr_name(attr)) return py::Object::py_getattr(attr);
        return attr == "__name__" ? name : qualname;
    }

private:
    static bool hasattr_name(std::string_view attr) {
        return attr == "__name__" || attr == "__qualname__";
    }
};

inline py::Any type_of(const py::Any& x) {
    if (py::is_none(x)) return py::None;
    return py::Any(py::Ref<ClassValue>(new ClassValue(x)));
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

_AS_PLAIN = """// dataclasses.asdict() for a field: copies containers, turns dataclasses into dicts.
inline py::Any as_plain(const py::Any& x);
template <class T> py::Any as_plain(const py::List<T>& x);
template <class K, class V> py::Any as_plain(const py::Dict<K, V>& x);
template <class T> py::Any as_plain(const py::List<T>& x) {
    if (py::is_none(x)) return py::None;
    auto items = py::List<py::Any>::make();
    for (const auto& item : x) items.append(as_plain(item));
    return items;
}
template <class K, class V> py::Any as_plain(const py::Dict<K, V>& x) {
    if (py::is_none(x)) return py::None;
    auto items = py::Dict<py::Any, py::Any>::make();
    for (const auto& key : x) items.set(as_plain(py::Any(key)), as_plain(x[key]));
    return items;
}
inline py::Any as_plain(const py::Any& x) {
    if (x.object() && x.object()->py_is_tuple()) return x;
    if (x.object() && !x.object()->py_container().empty())
        py::throw_error<py::NotImplementedError>("asdict() of a field whose class is based on list or dict");
    if (x.is<py::List<py::Any>>() || x.is<py::VTuple<py::Any>>()) {
        auto items = py::List<py::Any>::make();
        for (py::Any item : x) items.append(as_plain(item));
        if (x.is<py::List<py::Any>>()) return items;
        return py::VTuple<py::Any>::make(items);
    }
    if (x.is<py::Dict<py::Any, py::Any>>()) {
        if (py::type_name(x) == "dict") {
            auto items = py::Dict<py::Any, py::Any>::make();
            for (py::Any key : x) items.set(as_plain(key), as_plain(x.getitem(key)));
            return items;
        }
        const py::Any same = x.call_method("copy");           // an OrderedDict stays one
        if (x.object()->py_is_dict()) {                       // Python gives Counter() pairs to count
            same.call_method("clear");
            for (py::Any key : x) same.setitem(py::Tuple<py::Any, py::Any>{key, x.getitem(key)}, 1);
            return same;
        }
        for (py::Any key : x) same.setitem(key, as_plain(x.getitem(key)));
        return same;
    }
    return x.hasattr("__asdict__") ? x.getattr("__asdict__") : x;
}"""

_RECORD_DICT = """// asdict(x) when only the running program knows the class of x.
inline py::Any record_dict(const py::Any& x) {
    if (!x.hasattr("__asdict__")) py::throw_type_error("asdict() should be called on dataclass instances");
    return x.getattr("__asdict__");
}"""

_REPLACED = """// replace(x, ...) when the object itself has to make the copy.
inline py::Any replaced(const py::Any& x, const py::Args& changes) {
    if (!x.hasattr("__replace__")) py::throw_type_error("replace() should be called on dataclass instances");
    return x.call_method_args("__replace__", changes);
}"""

_INTERN = """// A name for FuncMeta that is only known at run time (functools.wraps).
inline const char* intern(const py::Str& name) {
    static std::set<std::string> names;
    return names.insert(name.to_std()).first->c_str();
}"""

NAMESPACE = "pygen"
HELPERS = {"type_of": _CLASS_VALUE, "unpack_star": _UNPACK_STAR,
           "as_plain": _AS_PLAIN, "record_dict": _RECORD_DICT, "replaced": _REPLACED,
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
