// Bodies of builtins.hpp.
#pragma once

#include "builtins.hpp"

namespace py {

PYRT_COLD inline void throw_zip_strict(std::size_t argument, bool shorter) {
  throw_value_error("zip() argument " + std::to_string(argument + 1) + " is " + (shorter ? "shorter" : "longer") +
                    " than argument" + (argument == 1 ? " " : "s 1-") + std::to_string(argument));
}
PYRT_COLD inline void throw_sum_of_strings() { throw_type_error("sum() can't sum strings [use ''.join(seq) instead]"); }

inline Any sum_any(const Iter<Any>& items, Any start) {
  if (start.is_str()) throw_sum_of_strings();
  Any total = std::move(start);
  Any item;
  bool more = items.step(item);
  while (more) {
    if (total.is_float() && (item.is_float() || item.is_int())) {
      FloatSum sum(total.as_float());
      for (; more && (item.is_float() || item.is_int() || item.is_bool()); more = items.step(item)) {
        if (item.is_float()) {
          sum.add(item.as_float());
        } else {
          sum.add_int(to_double(item.as_int()));
        }
      }
      total = sum.result();
    } else {
      total = total + item;
      more = items.step(item);
    }
  }
  return total;
}

inline Iter<Any> reversed_any(const Any& x) {
  Object* o = x.object();
  if (auto* list = detail::object_cast<ListObj<Any>>(o)) return List<Any>(list).reversed();
  if (auto* range = detail::object_cast<RangeObj>(o)) return ReversedRange(range->value);
  if (auto* dict = detail::object_cast<DictObj<Any, Any>>(o)) return Dict<Any, Any>(dict).keys().reversed();
  if (auto* keys = detail::object_cast<DictViewObj<DictKeys<Any, Any>>>(o)) return keys->view.reversed();
  if (auto* values = detail::object_cast<DictViewObj<DictValues<Any, Any>>>(o)) return values->view.reversed();
  if (auto* pairs = detail::object_cast<DictViewObj<DictItems<Any, Any>>>(o)) return pairs->view.reversed();
  if (o && o->py_hasattr("__reversed__")) return iter_any(x.call_method("__reversed__"));
  const bool sequence = x.is_str() || detail::object_cast<VTupleObj<Any>>(o) || (o && o->py_hasattr("__getitem__"));
  if (!sequence) throw_type_error("'" + type_name_std(x) + "' object is not reversible");
  return ReversedSequence<Any>(x);
}

// `print` as a value, called with whatever its caller likes.
class PrintFunction final : public Object {
 public:
  Str py_type_name() override { return "builtin_function_or_method"; }
  Str py_repr() override { return "<built-in function print>"; }
  Any py_call(const Args& args) override {
    PrintOpts opts;
    for (const auto& [name, value] : args.kw) {
      if (name == "sep") opts.sep = value.is_none() ? Str(" ") : cast<Str>(value);
      else if (name == "end") opts.end = value.is_none() ? Str("\n") : cast<Str>(value);
      else if (name == "flush") opts.flush = truthy(value);
      else if (name == "file") opts.file = value;
      else throw_type_error("print() got an unexpected keyword argument '" + name.to_std() + "'");
    }
    List<Any> items = List<Any>::make();
    for (const Any& x : args.pos) items.append(x);
    print_to(opts, star(items));
    return Any();
  }
};
inline Any print_function() { return Any(Ref<Object>(new PrintFunction)); }

// max and min as values: any number of arguments, key= and default=.
class ExtremeFunction final : public Object {
 public:
  bool largest;
  explicit ExtremeFunction(bool max) : largest(max) {}
  Str py_type_name() override { return "builtin_function_or_method"; }
  Str py_repr() override { return largest ? "<built-in function max>" : "<built-in function min>"; }
  Any py_call(const Args& args) override {
    const std::string name = largest ? "max" : "min";
    Any key, otherwise;
    bool has_default = false;
    for (const auto& [word, value] : args.kw) {
      if (word == "key") key = value;
      else if (word == "default") otherwise = value, has_default = true;
      else throw_type_error(name + "() got an unexpected keyword argument '" + word.to_std() + "'");
    }
    if (args.pos.empty()) throw_type_error(name + " expected at least 1 argument, got 0");
    if (args.pos.size() > 1 && has_default) throw_type_error("Cannot specify a default for " + name + "() with multiple positional arguments");
    Any best, best_key;
    bool any = false;
    const auto look = [&](const Any& x) {
      const Any k = key.is_none() ? x : key.call(x);
      if (!any || (largest ? gt(k, best_key) : lt(k, best_key))) best = x, best_key = k, any = true;
    };
    if (args.pos.size() > 1) for (const Any& x : args.pos) look(x);
    else for (const Any& x : iter(args.pos[0])) look(x);
    if (any) return best;
    if (!has_default) throw_value_error(name + "() iterable argument is empty");
    return otherwise;
  }
};
inline Any max_function() { return Any(Ref<Object>(new ExtremeFunction(true))); }
inline Any min_function() { return Any(Ref<Object>(new ExtremeFunction(false))); }

}  // namespace py
