// Python's `pickle`: CPython's own format, so that either side reads what the other wrote.
//
// ---- What codegen emits for user classes (only in programs that import pickle) -----
//     inline static const bool py_pickles = py::pickle::add<Dog>();
//     void py_get_state(py::pickle::Pickler& to) {     // one call for each field
//         Animal::py_get_state(to);
//         to.field("name", name);
//     }
//     bool py_set_state(std::string_view field, const py::Any& value, py::pickle::Loader& from) {
//         if (field == "name") return from.restore(name, value), true;
//         return Animal::py_set_state(field, value, from);
//     }
//
// ---- Types -----------------------------------------------------------------------
// The loader builds list[Any], dict[Any, Any]...; a field of type list[int] gets a new list.
// One list that both such a field and an Any refer to would become two: that is refused at
// the end of loads() (Loader::finish).
#pragma once

#include <cstring>
#include <deque>
#include <functional>
#include <typeindex>
#include <unordered_map>

#include "enum.hpp"
#include "mod_collections.hpp"

namespace py::pickle {

inline const Int HIGHEST_PROTOCOL = 5;
inline const Int DEFAULT_PROTOCOL = 4;

#define X(name, base)                                                 \
  class name : public PYRT_BASE base {                                \
   public:                                                            \
    Str py_type_name() override { return #name; }                     \
    std::string_view py_module() override { return "_pickle"; }       \
  };
X(PickleError, Exception)
X(PicklingError, PickleError)
X(UnpicklingError, PickleError)
#undef X

class Pickler;
class Loader;

// ---- The classes of the program ---------------------------------------------------
struct Class {
  std::type_index type;
  Any (*blank)() = nullptr;                                 // an object without __init__()
  Any (*call)(const Any& argument) = nullptr;               // Color(1)
  void (*save)(const Object&, Pickler&) = nullptr;          // its state
  void (*build)(const Object&, const Any& state, Loader&) = nullptr;
  Any (*make)(const Any& items, Loader&) = nullptr;         // a named tuple
  bool is_exception = false;
  bool fills_itself = false;                                // it has an append() or __setitem__() of its own
};
struct Registry {
  std::vector<Class> all;
  std::unordered_map<std::string, const Class*> by_name;    // made by the first load

  const Class* of(const Object& o) const {
    for (const Class& c : all)
      if (c.type == std::type_index(typeid(o))) return &c;
    return nullptr;
  }
  const Class* named(const std::string& module, const std::string& name) {
    if (by_name.empty())
      for (const Class& c : all) {
        const Any one = c.blank();
        by_name[std::string(one.object()->py_module()) + "\n" + one.object()->py_type_qualname().to_std()] = &c;
      }
    const auto it = by_name.find(module + "\n" + name);
    return it == by_name.end() ? nullptr : it->second;
  }
};
inline Registry& registry() {
  static Registry r;
  return r;
}

[[noreturn]] inline void refuse(const std::string& what) { throw_error<NotImplementedError>("PyToCPP: pickle does not support " + what); }

// ---- Writing -----------------------------------------------------------------------
class Pickler {
 public:
  std::string out = "\x80\x04";

  template <class T>
  void save(const T& x) {
    if constexpr (std::same_as<T, Any>) save_any(x);
    else if constexpr (std::same_as<T, NoneType>) out += 'N';
    else if constexpr (std::same_as<T, bool>) out += x ? '\x88' : '\x89';
    else if constexpr (std::same_as<T, Int>) save_int(x);
    else if constexpr (std::floating_point<T>) save_float(x);
    else if constexpr (requires { x.has_own(); x.own(); }) save(x.get());
    else if constexpr (std::same_as<T, Str>) x.get() ? save_str(x.view()) : none();
    else if constexpr (std::same_as<T, Bytes>) x.get() ? sized(x.view(), 'C', 'B', '\x8e') : none();
    else if constexpr (std::same_as<T, ByteArray>) {
      if (!x.get()) return none();
      if (known(x.get())) return;
      global("builtins", "bytearray");
      sized(x.view(), 'C', 'B', '\x8e');
      out += "\x85R";
      remember(x.get());
    } else if constexpr (is_tuple<T>) save_tuple(x);
    else if constexpr (is_same_kind<T>) save_container(x);
    else if constexpr (py::detail::is_ref<T>) x.get() ? save_object(*x.get()) : none();
    else if constexpr (std::convertible_to<T, Any>) save_any(Any(x));
    else refuse("this type");
  }
  template <class T>
  void field(std::string_view name, const T& value) {
    if (name == "_contents") return;                        // the items of a class based on list or dict
    if constexpr (requires { value.has_own(); value.own(); }) {
      if (!value.has_own()) return;
    }
    if (fields_++ == 0) out += "}\x94(", ++memo_size_;
    save_str(name);
    save(value);
  }

 private:
  std::unordered_map<const Object*, std::size_t> memo_;
  std::vector<Any> kept_;                         // alive, so that no address is used twice
  std::size_t memo_size_ = 0, fields_ = 0;

  template <class T> static constexpr bool is_tuple = false;
  template <class... Ts> static constexpr bool is_tuple<Tuple<Ts...>> = true;
  template <class T> static constexpr bool is_same_kind = false;
  template <class T> static constexpr bool is_same_kind<List<T>> = true;
  template <class T> static constexpr bool is_same_kind<Set<T>> = true;
  template <class T> static constexpr bool is_same_kind<FrozenSet<T>> = true;
  template <class T> static constexpr bool is_same_kind<VTuple<T>> = true;
  template <class T> static constexpr bool is_same_kind<Deque<T>> = true;
  template <class T> static constexpr bool is_same_kind<Counter<T>> = true;
  template <class K, class V> static constexpr bool is_same_kind<Dict<K, V>> = true;

  void none() { out += 'N'; }
  void number(std::uint64_t n, int bytes) {
    for (int i = 0; i < bytes; ++i) out += static_cast<char>(n >> (8 * i));
  }
  void sized(std::string_view s, char small, char medium, char large) {
    if (s.size() < 256) out += small, number(s.size(), 1);
    else if (s.size() <= 0xFFFFFFFF) out += medium, number(s.size(), 4);
    else out += large, number(s.size(), 8);
    out += s;
  }
  void save_str(std::string_view s) { sized(s, '\x8c', 'X', '\x8d'); }
  void save_float(double x) {
    const auto bits = std::bit_cast<std::uint64_t>(x);
    out += 'G';
    for (int i = 7; i >= 0; --i) out += static_cast<char>(bits >> (8 * i));
  }
  void save_int(const Int& x) {
    if (!x.fits_i64()) refuse("integers of more than 64 bits");
    const std::int64_t n = x.to_i64();
    if (n >= 0 && n < 256) out += 'K', number(static_cast<std::uint64_t>(n), 1);
    else if (n >= 0 && n < 65536) out += 'M', number(static_cast<std::uint64_t>(n), 2);
    else if (n >= INT32_MIN && n <= INT32_MAX) out += 'J', number(static_cast<std::uint64_t>(n), 4);
    else {
      int bytes = 8;
      while (bytes > 1 && (n >> (8 * (bytes - 1) - 1) == 0 || n >> (8 * (bytes - 1) - 1) == -1)) --bytes;
      out += '\x8a', number(static_cast<std::uint64_t>(bytes), 1), number(static_cast<std::uint64_t>(n), bytes);
    }
  }
  bool known(const Object* o) {
    const auto it = memo_.find(o);
    if (it == memo_.end()) return false;
    if (it->second < 256) out += 'h', number(it->second, 1);
    else out += 'j', number(it->second, 4);
    return true;
  }
  void remember(Object* o) {
    out += '\x94';
    memo_[o] = memo_size_++;
    kept_.push_back(Any(Ref<Object>(o)));
  }
  void global(std::string_view module, std::string_view name) {
    save_str(module);
    save_str(name);
    out += '\x93';
  }

  template <class... Ts>
  void save_tuple(const Tuple<Ts...>& x) {
    constexpr std::size_t n = sizeof...(Ts);
    if constexpr (n == 0) out += ')';
    else {
      if constexpr (n > 3) out += '(';
      [&]<std::size_t... I>(std::index_sequence<I...>) { (save(x.template at<I>()), ...); }(std::make_index_sequence<n>());
      out += n > 3 ? 't' : static_cast<char>(0x84 + n);
    }
  }
  template <class T>
  void save_container(const T& x) {
    if (!x.get()) return none();
    Object* o = x.get();
    if (known(o)) return;
    const auto all = [&] { for (const auto& item : x) save(item); };
    const auto pairs = [&] {
      if (len(x) == Int(0)) return;
      out += '(';
      if constexpr (requires { typename Is<T>::dict; })
        for (const auto& [key, value] : x.items()) save(key), save(value);
      out += 'u';
    };
    if constexpr (requires { typename Is<T>::list; }) {
      out += ']';
      remember(o);
      if (len(x) > Int(0)) out += '(', all(), out += 'e';
    } else if constexpr (requires { typename Is<T>::tuple; }) {
      const std::int64_t n = len(x).to_i64();
      if (n == 0) return void(out += ')');
      if (n > 3) out += '(';
      all();
      if (memo_.contains(o)) {                       // it contains itself, through a list
        if (n > 3) out += '1';
        else out.append(static_cast<std::size_t>(n), '0');
        return void(known(o));
      }
      out += n > 3 ? 't' : static_cast<char>(0x84 + n);
      remember(o);
    } else if constexpr (requires { typename Is<T>::set; }) {
      out += '\x8f';
      remember(o);
      if (len(x) > Int(0)) out += '(', all(), out += '\x90';
    } else if constexpr (requires { typename Is<T>::frozenset; }) {
      out += '(', all(), out += '\x91';
      remember(o);
    } else if constexpr (requires { typename Is<T>::deque; }) {
      global("collections", "deque");
      if (x.get()->max_size == x.get()->kUnbounded) out += ")R";
      else out += ")", save_int(static_cast<std::int64_t>(x.get()->max_size)), out += "\x86R";
      remember(o);
      if (len(x) > Int(0)) out += '(', all(), out += 'e';
    } else {
      const std::string kind = o->py_type_name().to_std();
      if (kind == "Counter") {
        global("collections", "Counter");
        out += "}\x94", ++memo_size_, pairs(), out += "\x85R";
        remember(o);
      } else if (kind == "dict" || kind == "OrderedDict") {
        if (kind == "dict") out += '}';
        else global("collections", "OrderedDict"), out += ")R";
        remember(o);
        pairs();
      } else refuse("'" + kind + "' objects");
    }
  }
  template <class T> struct Is {};
  template <class T> struct Is<List<T>> { using list = void; };
  template <class T> struct Is<VTuple<T>> { using tuple = void; };
  template <class T> struct Is<Set<T>> { using set = void; };
  template <class T> struct Is<FrozenSet<T>> { using frozenset = void; };
  template <class T> struct Is<Deque<T>> { using deque = void; };
  template <class K, class V> struct Is<Dict<K, V>> { using dict = void; };
  template <class T> struct Is<Counter<T>> { using dict = void; };

  void save_any(const Any& x) {
    if (x.is_none()) return none();
    if (x.is_bool()) return save(static_cast<bool>(x.as_int() != Int(0)));
    if (x.is_int()) return save_int(x.as_int());
    if (x.is_float()) return save_float(x.as_float());
    if (x.is_str()) return save_str(x.as_str().view());
    const auto try_as = [&]<class H>(std::type_identity<H>) {
      if (!x.is<H>()) return false;
      save(py::cast<H>(x));
      return true;
    };
    if (!x.object()->py_is_tuple() && x.object()->py_container().empty() &&
        (try_as(std::type_identity<List<Any>>()) || try_as(std::type_identity<Counter<Any>>()) || try_as(std::type_identity<Dict<Any, Any>>()) || try_as(std::type_identity<VTuple<Any>>()) ||
         try_as(std::type_identity<Set<Any>>()) || try_as(std::type_identity<FrozenSet<Any>>()) || try_as(std::type_identity<Bytes>()) ||
         try_as(std::type_identity<ByteArray>()) || try_as(std::type_identity<Deque<Any>>())))
      return;
    save_object(*x.object());
  }
  void save_object(const Object& object) {
    Object& o = const_cast<Object&>(object);
    if (auto* f = dynamic_cast<FuncBase*>(&o)) {
      if (f->qualname().to_std().find('<') == std::string::npos) refuse("functions and classes as values");
      throw_error<PicklingError>("Can't pickle " + repr(Any(Ref<Object>(&o))).to_std() + ": it's not found as __main__." + f->qualname().to_std());
    }
    if (known(&o)) return;
    const Class* c = registry().of(o);
    if (!c) {
      const std::string name = o.py_type_name().to_std();
      if (name == "generator" || name.starts_with("_io.") || name == "TextIOWrapper" || name == "module" || name == "lock")
        throw_type_error("cannot pickle '" + name + "' object");
      refuse("'" + name + "' objects");
    }
    global(o.py_module(), o.py_type_qualname().view());
    if (const auto* e = dynamic_cast<const Enum*>(&o)) {
      save(e->value);
      out += "\x85R";
      return remember(&o);
    }
    if (c->make) {                                          // a named tuple: its items
      c->save(o, *this);
      out += '\x81';
      return remember(&o);
    }
    if (const auto* e = dynamic_cast<const BaseException*>(&o)) save(e->args), out += 'R';
    else out += ")\x81";
    remember(&o);
    if (const std::string_view kind = o.py_container(); !kind.empty()) {     // class Stack(list)
      if (kind != "list" && kind != "dict") refuse("classes based on " + std::string(kind));
      if (c->fills_itself) refuse("the class " + o.py_type_name().to_std() + ", which changes how items are added");
      const Any contents = o.py_contents();
      if (len(contents) > Int(0)) {
        out += '(';
        for (const Any& item : iter(contents)) {
          save_any(item);
          if (kind == "dict") save_any(contents.getitem(item));
        }
        out += kind == "dict" ? 'u' : 'e';
      }
    }
    const std::size_t outer = std::exchange(fields_, 0);
    c->save(o, *this);
    if (fields_ == 1'000'000'000) out += 'b';               // __getstate__() gave one value
    else if (fields_ > 0) out += "ub";
    fields_ = outer;
  }

 public:
  template <class T>
  void whole_state(const T& state) {
    save(state);
    fields_ = 1'000'000'000;
  }
};

// ---- Reading -----------------------------------------------------------------------
class Loader {
 public:
  Loader(std::string_view data) : s_(data) {}
  std::size_t used() const { return at_; }

  Any load() {
    Any result = run();
    stack_.clear();
    marks_.clear();
    memo_.clear();
    finish();
    return result;
  }

  // Puts a loaded value into a field.
  template <class T>
  void restore(T& to, const Any& value) {
    if constexpr (requires { to.has_own(); to.own(); }) restore(to.own(), value);
    else to = typed<T>(value);
  }
  // An argument of whatever type the parameter has.
  struct Argument {
    const Any& value;
    Loader& from;
    template <class T>
    operator T() const { return from.typed<std::remove_cvref_t<T>>(value); }
  };

  template <class T>
  T typed(const Any& value) {
    if constexpr (std::same_as<T, Any>) return value;
    else if constexpr (elements<T>::known) {
      if (value.is_none()) return T();
      if constexpr (elements<T>::any) {
        return py::cast<T>(value);
      } else {
        for (const auto& done : converted_)
          if (done.source.object() == value.object() && done.type == std::type_index(typeid(T))) return py::cast<T>(done.made);
        return convert<T>(value);
      }
    } else if constexpr (is_tuple<T>) {
      const VTuple<Any> items = py::cast<VTuple<Any>>(value);
      if (len(items) != Int(static_cast<std::int64_t>(T::size()))) throw_error<UnpicklingError>("a tuple of another length than before");
      return [&]<std::size_t... I>(std::index_sequence<I...>) {
        return T{typed<std::remove_cvref_t<decltype(std::declval<T>().template at<I>())>>(items[Int(static_cast<std::int64_t>(I))])...};
      }(std::make_index_sequence<T::size()>());
    } else {
      return py::cast<T>(value);
    }
  }

 private:
  struct Converted {
    Any source;
    std::type_index type;
    Any made;
    std::size_t done = 0;                            // items taken over so far
    std::function<void(Converted&)> more = {};
  };
  std::string_view s_;
  std::size_t at_ = 0;
  std::vector<Any> stack_;
  std::vector<std::size_t> marks_;
  std::unordered_map<std::uint64_t, Any> memo_;
  std::deque<Converted> converted_;
  std::uint64_t next_ = 0;

  template <class T> struct elements { static constexpr bool known = false; };
  template <class T> struct one { static constexpr bool known = true, any = std::same_as<T, Any>, grows = true; };
  template <class T> struct elements<List<T>> : one<T> {};
  template <class T> struct elements<Set<T>> : one<T> {};
  template <class T> struct elements<Deque<T>> : one<T> {};
  template <class T> struct elements<Counter<T>> : one<T> {};
  template <class T> struct elements<FrozenSet<T>> : one<T> { static constexpr bool grows = false; };
  template <class T> struct elements<VTuple<T>> : one<T> { static constexpr bool grows = false; };
  template <class K, class V> struct elements<Dict<K, V>> {
    static constexpr bool known = true, any = std::same_as<K, Any> && std::same_as<V, Any>, grows = true;
  };
  template <class T> static constexpr bool is_tuple = false;
  template <class... Ts> static constexpr bool is_tuple<Tuple<Ts...>> = true;
  template <class T> static constexpr bool is_dict = false;
  template <class K, class V> static constexpr bool is_dict<Dict<K, V>> = true;
  template <class T> static constexpr bool is_dict<Counter<T>> = true;
  template <class T> static constexpr bool is_deque = false;
  template <class T> static constexpr bool is_deque<Deque<T>> = true;

  template <class T>
  T convert(const Any& value) {
    if constexpr (!elements<T>::grows) {
      using E = typename T::value_type;
      List<E> items = List<E>::make();
      for (const Any& item : iter(value)) items.append(typed<E>(item));
      const T made = T::make(items);
      converted_.push_back({value, std::type_index(typeid(T)), Any(made)});
      return made;
    } else {
      const std::string kind = type_name(value).to_std();
      T made = T::make();
      const std::string wanted = type_name(made).to_std();
      if (kind != wanted) {
        if constexpr (is_dict<T>) refuse("'" + kind + "' in an attribute that holds '" + wanted + "'");
        else throw_type_error("expected " + wanted + ", got " + kind);
      }
      if constexpr (is_deque<T>) made.get()->max_size = py::cast<Deque<Any>>(value).get()->max_size;
      converted_.push_back({value, std::type_index(typeid(T)), Any(made)});
      Converted& entry = converted_.back();
      entry.more = [this, made](Converted& c) {
        const std::size_t size = static_cast<std::size_t>(len(c.source).to_i64());
        if (size == c.done) return;
        const std::size_t from = std::exchange(c.done, size);
        std::size_t i = 0;
        if constexpr (is_dict<T>) {
          const Any source = c.source;
          for (const Any& key : List<Any>::make(iter(source)))
            if (i++ >= from) {
              using K = std::remove_cvref_t<decltype(std::declval<typename T::key_type>())>;
              made.set(typed<K>(key), typed<typename T::mapped_type>(source.getitem(key)));
            }
        } else {
          const Any source = c.source;
          for (const Any& item : List<Any>::make(iter(source)))
            if (i++ >= from) {
              if constexpr (requires { made.append(typed<typename T::value_type>(item)); }) made.append(typed<typename T::value_type>(item));
              else made.add(typed<typename T::value_type>(item));
            }
        }
      };
      entry.more(entry);
      return made;
    }
  }

  // Lists that grew after a field took them over; then: is any of them still used as it was?
  void finish() {
    for (bool again = true; again;) {
      again = false;
      for (std::size_t i = 0; i < converted_.size(); ++i) {
        Converted& c = converted_[i];
        const std::size_t before = c.done;
        if (c.more) c.more(c);
        again |= c.done != before;
      }
    }
    for (bool again = true; again;) {
      again = false;
      for (Converted& c : converted_)
        if (c.source.is_object() && c.source.object()->py_refcount() == 1) c.source = Any(), again = true;
    }
    for (std::size_t i = 0; i < converted_.size(); ++i) {
      if (!converted_[i].source.is_object() || !converted_[i].more) continue;
      std::int64_t ours = 0;                           // one source can have become two types
      for (const Converted& c : converted_) ours += c.source.is_object() && c.source.object() == converted_[i].source.object();
      if (ours > 1 || converted_[i].source.object()->py_refcount() > ours)
        refuse("a " + type_name(converted_[i].source).to_std() + " that is shared between attributes of different types");
    }
    converted_.clear();
  }

  [[noreturn]] static void bad(const std::string& why) { throw_error<UnpicklingError>(why); }
  std::string_view take(std::uint64_t n) {
    if (n > s_.size() - at_) {
      if (at_ == s_.size()) throw_error<EOFError>("Ran out of input");
      bad("pickle data was truncated");
    }
    const auto part = s_.substr(at_, n);
    at_ += n;
    return part;
  }
  std::uint64_t number(int bytes) {
    const auto b = take(static_cast<std::uint64_t>(bytes));
    std::uint64_t n = 0;
    for (int i = 0; i < bytes; ++i) n |= static_cast<std::uint64_t>(static_cast<unsigned char>(b[static_cast<std::size_t>(i)])) << (8 * i);
    return n;
  }
  std::string line() {
    const auto end = s_.find('\n', at_);
    if (end == std::string_view::npos) bad("pickle data was truncated");
    const std::string text(s_.substr(at_, end - at_));
    at_ = end + 1;
    return text;
  }
  Int long_of(std::string_view b) {
    if (b.empty()) return 0;
    if (b.size() > 8) throw_error<OverflowError>("PyToCPP: pickle holds an integer of more than 64 bits");
    std::uint64_t n = b.back() & 0x80 ? ~std::uint64_t{0} : 0;
    for (std::size_t i = b.size(); i-- > 0;) n = n << 8 | static_cast<unsigned char>(b[i]);
    return static_cast<std::int64_t>(n);
  }
  Any pop() {
    if (stack_.empty() || (!marks_.empty() && stack_.size() <= marks_.back())) bad("unpickling stack underflow");
    Any x = std::move(stack_.back());
    stack_.pop_back();
    return x;
  }
  Any& top() {
    if (stack_.empty()) bad("unpickling stack underflow");
    return stack_.back();
  }
  std::vector<Any> to_mark() {
    if (marks_.empty()) bad("could not find MARK");
    const auto from = stack_.begin() + static_cast<std::ptrdiff_t>(marks_.back());
    marks_.pop_back();
    std::vector<Any> items(std::make_move_iterator(from), std::make_move_iterator(stack_.end()));
    stack_.erase(from, stack_.end());
    return items;
  }
  static Any tuple(const std::vector<Any>& items) {
    List<Any> l = List<Any>::make();
    for (const Any& x : items) l.append(x);
    return Any(VTuple<Any>::make(l));
  }
  const Any& recall(std::uint64_t i) {
    const auto it = memo_.find(i);
    if (it == memo_.end()) bad("Memo value not found at index " + std::to_string(i));
    return it->second;
  }

  // A class that the pickle mentions, while it is on the stack.
  class Global final : public Object {
   public:
    std::string module, name;
    const Class* ours;
    Global(std::string m, std::string n) : module(std::move(m)), name(std::move(n)), ours(registry().named(module, name)) {
      if (module == "__builtin__") module = "builtins";
      if (module == "copy_reg") module = "copyreg";
    }
    Str py_type_name() override { return "type"; }
  };
  void push_global(std::string module, std::string name) {
    Ref<Global> g(new Global(std::move(module), std::move(name)));
    if (!g->ours) {
      static const char* const known[] = {"builtins.set", "builtins.frozenset", "builtins.bytearray", "builtins.object", "collections.deque",
                                          "collections.Counter", "collections.OrderedDict", "copyreg._reconstructor", "_codecs.encode", "builtins.bytes", "builtins.tuple"};
      const std::string full = g->module + "." + g->name;
      if (std::ranges::none_of(known, [&](const char* k) { return full == k; })) {
        if (g->module == "__main__") throw_error<AttributeError>("Can't get attribute '" + g->name + "' on <module '__main__'>");
        refuse("the class " + full);
      }
    }
    stack_.push_back(Any(Ref<Object>(g.get())));
  }
  static Global& global_of(const Any& x) {
    auto* g = x.is_object() ? dynamic_cast<Global*>(x.object()) : nullptr;
    if (!g) bad("the pickle calls something that is not a class");
    return *g;
  }
  Any new_object(const Any& cls, const Any& args) {
    Global& g = global_of(cls);
    if (!g.ours) return reduce(cls, args);
    return g.ours->make ? g.ours->make(args, *this) : g.ours->blank();
  }
  Any reduce(const Any& cls, const Any& args) {
    Global& g = global_of(cls);
    const VTuple<Any> a = py::cast<VTuple<Any>>(args);
    const auto count = len(a).to_i64();
    if (g.ours) {
      if (g.ours->call && count == 1) return g.ours->call(a[0]);
      if (g.ours->is_exception) {
        Any e = g.ours->blank();
        dynamic_cast<BaseException&>(*e.object()).args = a;
        return e;
      }
      if (g.ours->make) return g.ours->make(args, *this);
      refuse("__reduce__() of the class " + g.name);
    }
    if (g.name == "_reconstructor") return new_object(a[0], count > 2 && !a[2].is_none() ? a[2] : Any(VTuple<Any>::make()));
    if (g.name == "set") return Any(count ? Set<Any>::make(a[0]) : Set<Any>::make());
    if (g.name == "frozenset") return Any(count ? FrozenSet<Any>::make(a[0]) : FrozenSet<Any>::make());
    if (g.name == "encode" || g.name == "bytes" || g.name == "bytearray") {
      std::string raw;
      if (count && a[0].is_str()) {                        // protocol 0 to 2: text in Latin-1
        for (const Any& c : iter(a[0])) raw += static_cast<char>(ord(py::cast<Str>(c)).to_i64());
      } else if (count) raw = py::cast<Bytes>(a[0]).view();
      return g.name == "bytearray" ? Any(ByteArray(raw)) : Any(Bytes(raw));
    }
    if (g.name == "Counter") {
      auto counter = Counter<Any>::make();
      if (count) for (const auto& [key, value] : py::cast<Dict<Any, Any>>(a[0]).items()) counter.set(key, py::cast<Int>(value));
      return Any(counter);
    }
    if (g.name == "OrderedDict") return Any(OrderedDict<Any, Any>::make());
    if (g.name == "deque") {
      auto d = Deque<Any>::make();
      if (count > 1 && !a[1].is_none()) d.get()->max_size = static_cast<std::size_t>(py::cast<Int>(a[1]).to_i64());
      if (count) for (const Any& x : iter(a[0])) d.append(x);
      return Any(d);
    }
    refuse("the class " + g.name);
  }
  static Any inside(const Any& x) {
    return x.is_object() && !x.object()->py_container().empty() ? x.object()->py_contents() : x;
  }
  void extend(const Any& target, const std::vector<Any>& items) {
    const Any to = inside(target);
    for (const Any& x : items) to.call_method("append", x);
  }
  void set_items(const Any& target, const std::vector<Any>& items) {
    const Any to = inside(target);
    for (std::size_t i = 0; i + 1 < items.size(); i += 2) to.setitem(items[i], items[i + 1]);
  }

  Any run() {
    const auto push = [&](auto&& x) { stack_.push_back(Any(std::forward<decltype(x)>(x))); };
    const auto text = [&](std::uint64_t n) { push(Str(std::string(take(n)))); };
    const auto raw = [&](std::uint64_t n) { push(Bytes(std::string(take(n)))); };
    for (;;) {
      if (at_ == s_.size()) throw_error<EOFError>("Ran out of input");
      const auto op = static_cast<unsigned char>(s_[at_++]);
      switch (op) {
        case 0x80: if (number(1) > 5) throw_value_error("unsupported pickle protocol: " + std::to_string(static_cast<unsigned char>(s_[at_ - 1]))); break;
        case 0x95: number(8); break;
        case '(': marks_.push_back(stack_.size()); break;
        case '.': return pop();
        case '0': if (!marks_.empty() && marks_.back() == stack_.size()) marks_.pop_back(); else pop(); break;
        case '1': to_mark(); break;
        case '2': push(Any(top())); break;
        case 'N': push(None); break;
        case 0x88: push(true); break;
        case 0x89: push(false); break;
        case 'K': push(Int(static_cast<std::int64_t>(number(1)))); break;
        case 'M': push(Int(static_cast<std::int64_t>(number(2)))); break;
        case 'J': push(Int(static_cast<std::int64_t>(static_cast<std::int32_t>(number(4))))); break;
        case 0x8a: push(long_of(take(number(1)))); break;
        case 0x8b: push(long_of(take(number(4)))); break;
        case 'I': case 'L': {
          std::string t = line();
          if (op == 'I' && (t == "00" || t == "01")) { push(t == "01"); break; }
          if (!t.empty() && t.back() == 'L') t.pop_back();
          push(int_(Str(t)));
          break;
        }
        case 'F': push(float_(Str(line()))); break;
        case 'G': {
          std::uint64_t bits = 0;
          for (const char c : take(8)) bits = bits << 8 | static_cast<unsigned char>(c);
          push(std::bit_cast<double>(bits));
          break;
        }
        case 0x8c: text(number(1)); break;
        case 'X': text(number(4)); break;
        case 0x8d: text(number(8)); break;
        case 'V': {
          std::string t;
          const std::string escaped = line();
          for (std::size_t i = 0; i < escaped.size(); ++i) {
            const bool four = escaped.compare(i, 2, "\\u") == 0, eight = escaped.compare(i, 2, "\\U") == 0;
            if (!four && !eight) {
              utf8_append(t, static_cast<unsigned char>(escaped[i]));
              continue;
            }
            const std::size_t n = four ? 4 : 8;
            utf8_append(t, static_cast<char32_t>(std::stoul(escaped.substr(i + 2, n), nullptr, 16)));
            i += n + 1;
          }
          push(Str(t));
          break;
        }
        case 'C': raw(number(1)); break;
        case 'B': raw(number(4)); break;
        case 0x8e: raw(number(8)); break;
        case 0x96: push(ByteArray(std::string(take(number(8))))); break;
        case 'S': case 'T': case 'U': refuse("strings of Python 2");
        case ')': push(VTuple<Any>::make()); break;
        case 0x85: case 0x86: case 0x87: {
          std::vector<Any> items(op - 0x84u);
          for (std::size_t i = items.size(); i-- > 0;) items[i] = pop();
          stack_.push_back(tuple(items));
          break;
        }
        case 't': { const auto items = to_mark(); stack_.push_back(tuple(items)); break; }
        case ']': push(List<Any>::make()); break;
        case 'l': { const auto items = to_mark(); push(List<Any>::make()); extend(top(), items); break; }
        case 'a': { const Any x = pop(); extend(top(), {x}); break; }
        case 'e': { const auto items = to_mark(); extend(top(), items); break; }
        case '}': push(Dict<Any, Any>::make()); break;
        case 'd': { const auto items = to_mark(); push(Dict<Any, Any>::make()); set_items(top(), items); break; }
        case 's': { const Any value = pop(), key = pop(); set_items(top(), {key, value}); break; }
        case 'u': { const auto items = to_mark(); set_items(top(), items); break; }
        case 0x8f: push(Set<Any>::make()); break;
        case 0x90: { const auto items = to_mark(); for (const Any& x : items) top().call_method("add", x); break; }
        case 0x91: {
          const auto items = to_mark();
          List<Any> l = List<Any>::make();
          for (const Any& x : items) l.append(x);
          push(FrozenSet<Any>::make(l));
          break;
        }
        case 'c': { std::string module = line(); push_global(std::move(module), line()); break; }
        case 0x93: { const Any name = pop(), module = pop(); push_global(py::cast<Str>(module).to_std(), py::cast<Str>(name).to_std()); break; }
        case 'R': { const Any args = pop(), f = pop(); stack_.push_back(reduce(f, args)); break; }
        case 0x81: { const Any args = pop(), cls = pop(); stack_.push_back(new_object(cls, args)); break; }
        case 0x92: { pop(); const Any args = pop(), cls = pop(); stack_.push_back(new_object(cls, args)); break; }
        case 'o': {
          const auto items = to_mark();
          if (items.empty()) bad("the pickle calls nothing");
          stack_.push_back(new_object(items[0], tuple({items.begin() + 1, items.end()})));
          break;
        }
        case 'b': {
          const Any state = pop();
          if (!top().is_object()) bad("state for something without attributes");
          const Class* c = registry().of(*top().object());
          if (!c || !c->build) refuse("state for '" + type_name(top()).to_std() + "' objects");
          c->build(*top().object(), state, *this);
          break;
        }
        case 'p': { const std::string n = line(); memo_[std::stoull(n)] = top(); break; }
        case 'q': { const auto i = number(1); memo_[i] = top(); break; }
        case 'r': { const auto i = number(4); memo_[i] = top(); break; }
        case 0x94: memo_[memo_.size()] = top(); break;
        case 'g': { const std::string n = line(); push(Any(recall(std::stoull(n)))); break; }
        case 'h': push(Any(recall(number(1)))); break;
        case 'j': push(Any(recall(number(4)))); break;
        default: {
          char shown[32];
          if (op >= 0x20 && op < 0x7f) std::snprintf(shown, sizeof shown, "'%c'", op);
          else std::snprintf(shown, sizeof shown, "'\\x%02x'", op);
          bad(std::string("invalid load key, ") + shown + ".");
        }
      }
    }
  }
};

// ---- Registration ------------------------------------------------------------------
namespace detail {
template <class C>
void build(const Object& object, const Any& state, Loader& from) {
  C& o = const_cast<C&>(dynamic_cast<const C&>(object));
  if constexpr (requires { o.__setstate__(Loader::Argument{state, from}); }) {
    o.__setstate__(Loader::Argument{state, from});
  } else {
    const auto fill = [&](const Any& part) {
      if (part.is_none()) return;
      for (const auto& [key, value] : py::cast<Dict<Any, Any>>(part).items()) {
        const std::string name = py::cast<Str>(key).to_std();
        if (!o.py_set_state(name, value, from))
          throw_error<AttributeError>("PyToCPP: the pickled '" + o.py_type_name().to_std() + "' has the attribute '" + name + "', which the class does not set");
      }
    };
    if (state.is<VTuple<Any>>()) for (const Any& part : py::cast<VTuple<Any>>(state)) fill(part);   // __slots__
    else fill(state);
  }
  if constexpr (requires { o.py_finished; }) o.py_finished = true;
}
}  // namespace detail

template <class C>
bool add() {
  if constexpr (std::derived_from<C, Enum>) {
    if constexpr (requires { C::py_members(); })
      registry().all.push_back({.type = typeid(C), .blank = [] { return Any(C::py_members()[0]); },
                                .call = [](const Any& x) { return Any(C::py_from_value(x)); }});
  } else if constexpr (!std::is_abstract_v<C>) {
    Class c{.type = typeid(C), .blank = [] { return Any(Ref<C>(new C())); }};
    c.save = [](const Object& o, Pickler& to) {
      const C& x = dynamic_cast<const C&>(o);
      if constexpr (requires(C& m) { m.__getstate__(); }) to.whole_state(const_cast<C&>(x).__getstate__());
      else const_cast<C&>(x).py_get_state(to);
    };
    c.build = &detail::build<C>;
    c.is_exception = std::derived_from<C, BaseException>;
    c.fills_itself = requires { C::py_fills_itself; };
    registry().all.push_back(c);
  }
  return true;
}
template <class C>
bool add_tuple() {
  registry().all.push_back({.type = typeid(C), .blank = [] { return Any(Ref<C>(new C())); },
                            .save = [](const Object& o, Pickler& to) { to.save(const_cast<C&>(dynamic_cast<const C&>(o)).py_items()); },
                            .make = [](const Any& items, Loader& from) { return Any(C::py_from_items(items, from)); }});
  return true;
}

// ---- The functions ------------------------------------------------------------------
namespace detail {
template <class T>
std::string pickled(const T& x, const Any& protocol) {
  if (!protocol.is_none() && py::cast<Int>(protocol) > Int(5)) throw_value_error("pickle protocol must be <= 5");
  Pickler p;
  p.save(x);
  p.out += '.';
  return std::move(p.out);
}
}  // namespace detail
template <class T>
Bytes dumps(const T& x, const Any& protocol = None, bool = true) { return Bytes(detail::pickled(x, protocol)); }
template <class S>
Any loads(const S& data, bool = true, const Str& = {}, const Str& = {}) {
  std::string raw;
  if constexpr (std::same_as<S, Any>) {
    if (data.template is<ByteArray>()) raw = py::cast<ByteArray>(data).view();
    else if (data.template is<Bytes>()) raw = py::cast<Bytes>(data).view();
    else throw_type_error("a bytes-like object is required, not '" + type_name(data).to_std() + "'");
  } else if constexpr (requires { std::string_view(data.view()); } && !std::same_as<S, Str>) raw = data.view();
  else throw_type_error("a bytes-like object is required, not '" + type_name(data).to_std() + "'");
  return Loader(raw).load();
}
template <class T, class F>
void dump(const T& x, const F& file, const Any& protocol = None, bool = true) {
  const Bytes data(detail::pickled(x, protocol));
  if constexpr (std::same_as<F, Any>) file.call_method("write", data);
  else if constexpr (requires { file.write(data); }) file.write(data);
  else if constexpr (requires { file->write(data); }) file->write(data);
  else Any(file).call_method("write", data);
}
// Reads on to the end of the file, then goes back to the end of this pickle.
template <class F>
Any load(const F& f, bool = true, const Str& = {}, const Str& = {}) {
  const Any file(f);
  const Any read = file.call_method("read");
  if (!read.is<Bytes>()) throw_type_error("a bytes-like object is required, not '" + type_name(read).to_std() + "'");
  const Bytes data = py::cast<Bytes>(read);
  Loader loader(data.view());
  Any result = loader.load();
  if (const auto left = data.view().size() - loader.used())
    file.call_method("seek", Int(-static_cast<std::int64_t>(left)), Int(1));
  return result;
}

}  // namespace py::pickle
