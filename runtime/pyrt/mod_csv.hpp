// Python's csv: reader, writer, DictReader, DictWriter.  The parser and the
// quoting rules follow CPython's _csv.c.  Dialect objects, escapechar, strict and
// converting reads (QUOTE_NONNUMERIC) are not supported.
#pragma once

#include <functional>
#include <string>

#include "pyrt.hpp"

namespace py {
namespace csv {

inline const Int QUOTE_MINIMAL = 0, QUOTE_ALL = 1, QUOTE_NONNUMERIC = 2, QUOTE_NONE = 3;

class Error : public PYRT_BASE Exception {
 public:
  Str py_type_name() override { return "Error"; }
  std::string_view py_module() override { return "_csv"; }
};

namespace detail {
[[noreturn]] inline void fail(const std::string& message) { throw_new<Error>(Str(message)); }

struct Dialect {
  std::string delimiter = ",", quote = "\"", terminator = "\r\n";
  bool skip_space = false, doublequote = true;
  int quoting = 0;

  Dialect() = default;
  Dialect(const Str& delimiter_, const Str& quotechar, bool skip, const Str& lineterminator, const Int& quoting_, bool doublequote_)
      : skip_space(skip), doublequote(doublequote_) {
    if (delimiter_.is_none() || len(delimiter_) != Int(1)) throw_type_error("\"delimiter\" must be a 1-character string");
    delimiter = delimiter_.to_std();
    if (quoting_ < Int(0) || quoting_ > Int(3)) throw_type_error("bad \"quoting\" value");
    quoting = static_cast<int>(quoting_.to_i64());
    if (quotechar.is_none()) {
      if (quoting == 0) quoting = 3;
      if (quoting != 3) throw_type_error("quotechar must be set if quoting enabled");
      quote.clear();
    } else {
      if (len(quotechar) != Int(1)) throw_type_error("\"quotechar\" must be a unicode character or None");
      quote = quotechar.to_std();
    }
    if (lineterminator.is_none()) throw_type_error("\"lineterminator\" must be a string");
    terminator = lineterminator.to_std();
  }
};

// Any argument as an Any; generator expressions go through iter().
template <class X>
Any box(const X& x) {
  if constexpr (std::constructible_from<Any, const X&>) return Any(x);
  else return Any(iter(X(x)));
}

// Every item of any Python iterable, boxed.
template <class X>
List<Any> items(const X& xs) {
  auto out = List<Any>::make();
  const Any boxed = box(xs);
  for (const Any& x : each<Any>(boxed)) out.append(x);
  return out;
}

// A column name list: the caller's own list when it already is a list[str].
template <class X>
List<Str> names(const X& xs) {
  if constexpr (std::same_as<X, List<Str>>) {
    return xs;
  } else if constexpr (std::same_as<X, NoneType>) {
    return None;
  } else {
    const Any boxed = box(xs);
    if (is_none(boxed)) return None;
    auto out = List<Str>::make();
    for (const Any& x : each<Any>(boxed)) out.append(cast<Str>(x));
    return out;
  }
}

template <class X>
Iter<Any> lines(X source) {
  for (auto&& line : each<Any>(source)) co_yield Any(line);
}
}  // namespace detail

class Reader final : public Object {
 public:
  Reader(Iter<Any> source, detail::Dialect dialect) : source_(std::move(source)), d_(std::move(dialect)) {}

  Int line_num() const { return line_num_; }

  // The next record; false at the end of the input.
  bool read(List<Str>& row) {
    enum class State { StartRecord, StartField, InField, InQuoted, QuoteInQuoted, EatCrNl };
    State state = State::StartRecord;
    std::string field;
    std::int64_t length = 0;
    row = List<Str>::make();
    const auto save = [&] {
      row.append(Str(field));
      field.clear();
      length = 0;
    };
    const auto add = [&](std::string_view c) {
      if (++length > 131072) detail::fail("field larger than field limit (131072)");
      field += c;
    };
    // c is empty at the end of a line.
    const auto process = [&](std::string_view c) {
      const bool eol = c.empty(), newline = c == "\n" || c == "\r";
      const bool quote = d_.quoting != 3 && !eol && c == d_.quote;
      const State after = eol ? State::StartRecord : State::EatCrNl;
      switch (state) {
        case State::StartRecord:
          if (eol) return;
          if (newline) {
            state = State::EatCrNl;
            return;
          }
          state = State::StartField;
          [[fallthrough]];
        case State::StartField:
          if (eol || newline) save(), state = after;
          else if (quote) state = State::InQuoted;
          else if (c == " " && d_.skip_space) return;
          else if (c == d_.delimiter) save();
          else add(c), state = State::InField;
          return;
        case State::InField:
          if (eol || newline) save(), state = after;
          else if (c == d_.delimiter) save(), state = State::StartField;
          else add(c);
          return;
        case State::InQuoted:
          if (eol) return;
          if (quote) state = d_.doublequote ? State::QuoteInQuoted : State::InField;
          else add(c);
          return;
        case State::QuoteInQuoted:
          if (quote) add(c), state = State::InQuoted;
          else if (c == d_.delimiter) save(), state = State::StartField;
          else if (eol || newline) save(), state = after;
          else add(c), state = State::InField;
          return;
        case State::EatCrNl:
          if (eol) state = State::StartRecord;
          else if (!newline)
            detail::fail("new-line character seen in unquoted field - do you need to open the file with newline=''?");
          return;
      }
    };
    do {
      Any line;
      try {
        line = next(source_);
      } catch (Raised& e) {
        if (!e.is<StopIteration>()) throw;
        if (length != 0 || state == State::InQuoted) {
          save();
          return true;
        }
        return false;
      }
      if (!line.is<Str>())
        detail::fail("iterator should return strings, not " + type_name(line).to_std() +
                     " (the file should be opened in text mode)");
      line_num_ = line_num_ + Int(1);
      const Str text = cast<Str>(line);
      const std::string_view view = text.view();
      for (std::size_t i = 0; i < view.size();) {
        const auto lead = static_cast<unsigned char>(view[i]);
        const std::size_t size = lead >= 0xF0 ? 4 : lead >= 0xE0 ? 3 : lead >= 0xC0 ? 2 : 1;
        process(view.substr(i, size));
        i += size;
      }
      process({});
    } while (state != State::StartRecord);
    return true;
  }

  Iter<List<Str>> __iter__() { return each_row(self(this)); }
  List<Str> __next__() {
    List<Str> row;
    if (!read(row)) throw_new<StopIteration>();
    return row;
  }

  Str py_type_name() override { return "reader"; }
  std::string_view py_module() override { return "_csv"; }
  Iter<Any> py_iter() override { return Iter<Any>(__iter__()); }
  Any py_next() override { return Any(__next__()); }
  Any py_getattr(std::string_view name) override {
    if (name == "line_num") return line_num_;
    return Object::py_getattr(name);
  }

 private:
  static Iter<List<Str>> each_row(Ref<Reader> reader) {
    // Rows are moved out: a row nobody else holds can still change element type.
    for (List<Str> row; reader->read(row);) co_yield std::move(row);
  }
  Iter<Any> source_;
  detail::Dialect d_;
  Int line_num_ = 0;
};

class Writer final : public Object {
 public:
  Writer(std::function<Any(const Str&)> sink, detail::Dialect dialect) : sink_(std::move(sink)), d_(std::move(dialect)) {}

  template <class Row>
  Any writerow(const Row& row) {
    const Any boxed = detail::box(row);
    std::string out;
    std::int64_t count = 0;
    try {
      for (const Any& field : each<Any>(boxed)) append(out, field, count++);
    } catch (Raised& e) {
      if (count != 0 || !e.is<TypeError>()) throw;
      detail::fail("iterable expected, not " + type_name(boxed).to_std());
    }
    if (count > 0 && out.empty()) {
      if (d_.quoting == 3) detail::fail("single empty field record must be quoted");
      out = d_.quote + d_.quote;
    }
    out += d_.terminator;
    return sink_(Str(out));
  }
  template <class Rows>
  void writerows(const Rows& rows) {
    const Any boxed = detail::box(rows);
    for (const Any& row : each<Any>(boxed)) writerow(row);
  }

  Str py_type_name() override { return "writer"; }
  std::string_view py_module() override { return "_csv"; }
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "writerow") return writerow(BoundArgs(name, args, {"row"}, 1).get<Any>(0));
    if (name == "writerows") return writerows(BoundArgs(name, args, {"rows"}, 1).get<Any>(0)), Any();
    return Object::py_call_method(name, args);
  }

 private:
  static bool is_number(const Any& x) {
    return x.is_int() || x.is_bool() || x.is_float() || (!is_none(x) && !x.is_str() && x.hasattr("__float__"));
  }
  void append(std::string& out, const Any& value, std::int64_t index) {
    bool quoted = d_.quoting == 1 || (d_.quoting == 2 && !is_number(value));
    std::string text;
    if (!is_none(value)) text = str(value).to_std();
    std::string escaped;
    for (std::size_t i = 0; i < text.size();) {
      const auto lead = static_cast<unsigned char>(text[i]);
      const std::size_t size = lead >= 0xF0 ? 4 : lead >= 0xE0 ? 3 : lead >= 0xC0 ? 2 : 1;
      const std::string_view c = std::string_view(text).substr(i, size);
      i += size;
      const bool is_quote = !d_.quote.empty() && c == d_.quote;
      if (c == d_.delimiter || c == "\n" || c == "\r" || is_quote || d_.terminator.find(c) != std::string::npos) {
        if (d_.quoting == 3 || (is_quote && !d_.doublequote)) detail::fail("need to escape, but no escapechar set");
        if (is_quote) escaped += c;
        quoted = true;
      }
      escaped += c;
    }
    if (text.empty() && d_.delimiter == " " && d_.skip_space) {
      if (d_.quoting == 3) detail::fail("empty field must be quoted if delimiter is a space and skipinitialspace is true");
      quoted = true;
    }
    if (index > 0) out += d_.delimiter;
    if (quoted) out += d_.quote + escaped + d_.quote;
    else out += escaped;
  }
  std::function<Any(const Str&)> sink_;
  detail::Dialect d_;
};

inline const Str default_quote = "\"";

template <class Source>
Ref<Reader> reader(const Source& source, const Str& delimiter = ",", const Str& quotechar = default_quote,
                   bool skipinitialspace = false, const Int& quoting = 0, bool doublequote = true) {
  if (quoting == QUOTE_NONNUMERIC) throw_value_error("csv.reader with QUOTE_NONNUMERIC is not supported by PyToCPP");
  detail::Dialect d(delimiter, quotechar, skipinitialspace, "\r\n", quoting, doublequote);
  return Ref<Reader>(new Reader(detail::lines(source), std::move(d)));
}

namespace detail {
template <class File>
std::function<Any(const Str&)> sink(File file) {
  return [file](const Str& text) mutable -> Any {
    if constexpr (std::same_as<File, Any>) {
      return file.call_method("write", text);
    } else if constexpr (std::is_void_v<decltype(file->write(text))>) {
      file->write(text);
      return Any();
    } else {
      return Any(file->write(text));
    }
  };
}
}  // namespace detail

template <class File>
Ref<Writer> writer(const File& file, const Str& delimiter = ",", const Str& quotechar = default_quote,
                   bool skipinitialspace = false, const Str& lineterminator = "\r\n", const Int& quoting = 0,
                   bool doublequote = true) {
  detail::Dialect d(delimiter, quotechar, skipinitialspace, lineterminator, quoting, doublequote);
  return Ref<Writer>(new Writer(detail::sink(file), std::move(d)));
}

// V is str, or Any when a restkey collects the extra fields of long rows.
template <class V>
class DictReader final : public Object {
 public:
  DictReader(Ref<Reader> reader, List<Str> fieldnames, Str restkey, Str restval)
      : reader_(std::move(reader)), fieldnames_(std::move(fieldnames)), restkey_(std::move(restkey)), restval_(std::move(restval)) {}

  List<Str> fieldnames() {
    if (is_none(fieldnames_)) {
      List<Str> row;
      if (reader_->read(row)) fieldnames_ = row;
    }
    return fieldnames_;
  }
  Int line_num() const { return reader_->line_num(); }

  bool read(Dict<Str, V>& out) {
    const List<Str> columns = fieldnames();
    List<Str> row;
    do {
      if (!reader_->read(row)) return false;
    } while (len(row) == Int(0));
    const std::int64_t width = len(columns).to_i64(), size = len(row).to_i64();
    out = Dict<Str, V>::make();
    for (std::int64_t i = 0; i < width && i < size; ++i) out.set(columns[Int(i)], V(row[Int(i)]));
    for (std::int64_t i = size; i < width; ++i) out.set(columns[Int(i)], V(restval_));
    if (size > width) {
      if constexpr (std::same_as<V, Any>) {
        auto rest = List<Any>::make();
        for (std::int64_t i = width; i < size; ++i) rest.append(Any(row[Int(i)]));
        out.set(restkey_, Any(rest));
      } else {
        detail::fail("row has more fields than fieldnames: pass restkey= to csv.DictReader (required by PyToCPP)");
      }
    }
    return true;
  }

  Iter<Dict<Str, V>> __iter__() { return each_row(self(this)); }
  Dict<Str, V> __next__() {
    Dict<Str, V> row;
    if (!read(row)) throw_new<StopIteration>();
    return row;
  }

  Str py_type_name() override { return "DictReader"; }
  std::string_view py_module() override { return "csv"; }
  Iter<Any> py_iter() override { return Iter<Any>(__iter__()); }
  Any py_next() override { return Any(__next__()); }
  Any py_getattr(std::string_view name) override {
    if (name == "fieldnames") return Any(fieldnames());
    if (name == "line_num") return line_num();
    return Object::py_getattr(name);
  }

 private:
  static Iter<Dict<Str, V>> each_row(Ref<DictReader> reader) {
    for (Dict<Str, V> row; reader->read(row);) co_yield std::move(row);
  }
  Ref<Reader> reader_;
  List<Str> fieldnames_;
  Str restkey_, restval_;
};

// DictReader(f, fieldnames, restkey=None, restval=None, ...)
template <class Source, class Names = NoneType>
Ref<DictReader<Str>> dict_reader(const Source& source, const Names& fieldnames = {}, NoneType = None, const Str& restval = None,
                                 const Str& delimiter = ",", const Str& quotechar = default_quote,
                                 bool skipinitialspace = false, const Int& quoting = 0, bool doublequote = true) {
  return Ref<DictReader<Str>>(new DictReader<Str>(reader(source, delimiter, quotechar, skipinitialspace, quoting, doublequote),
                                                  detail::names(fieldnames), None, restval));
}
template <class Source, class Names>
Ref<DictReader<Any>> dict_reader_rest(const Source& source, const Names& fieldnames, const Str& restkey, const Str& restval = None,
                                      const Str& delimiter = ",", const Str& quotechar = default_quote,
                                      bool skipinitialspace = false, const Int& quoting = 0, bool doublequote = true) {
  return Ref<DictReader<Any>>(new DictReader<Any>(reader(source, delimiter, quotechar, skipinitialspace, quoting, doublequote),
                                                  detail::names(fieldnames), restkey, restval));
}

class DictWriter final : public Object {
 public:
  template <class File, class Names, class Rest = Str>
  DictWriter(const File& file, const Names& fieldnames, const Rest& restval = Str(""), const Str& extrasaction = "raise",
             const Str& delimiter = ",", const Str& quotechar = default_quote, bool skipinitialspace = false,
             const Str& lineterminator = "\r\n", const Int& quoting = 0, bool doublequote = true)
      : fieldnames_(detail::names(fieldnames)), restval_(restval) {
    const std::string action = extrasaction.lower().to_std();
    if (action != "raise" && action != "ignore")
      throw_value_error(("extrasaction (" + extrasaction.to_std() + ") must be 'raise' or 'ignore'").c_str());
    raise_extra_ = action == "raise";
    writer_ = csv::writer(file, delimiter, quotechar, skipinitialspace, lineterminator, quoting, doublequote);
  }

  List<Str> fieldnames() const { return fieldnames_; }
  Any writeheader() { return writer_->writerow(fieldnames_); }
  template <class Row>
  Any writerow(const Row& rowdict) {
    const Any row = detail::box(rowdict);
    if (raise_extra_) {
      std::string wrong;
      for (const Any& key : each<Any>(row))
        if (!key.is<Str>() || !contains(fieldnames_, cast<Str>(key))) wrong += (wrong.empty() ? "" : ", ") + repr(key).to_std();
      if (!wrong.empty()) throw_value_error(("dict contains fields not in fieldnames: " + wrong).c_str());
    }
    auto values = List<Any>::make();
    for (const Str& name : fieldnames_) values.append(contains(row, name) ? row.getitem(name) : restval_);
    return writer_->writerow(values);
  }
  template <class Rows>
  void writerows(const Rows& rows) {
    const Any boxed = detail::box(rows);
    for (const Any& row : each<Any>(boxed)) writerow(row);
  }

  Str py_type_name() override { return "DictWriter"; }
  std::string_view py_module() override { return "csv"; }
  Any py_getattr(std::string_view name) override {
    if (name == "fieldnames") return Any(fieldnames_);
    return Object::py_getattr(name);
  }
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "writeheader") return BoundArgs(name, args, {}, 0), writeheader();
    if (name == "writerow") return writerow(BoundArgs(name, args, {"rowdict"}, 1).get<Any>(0));
    if (name == "writerows") return writerows(BoundArgs(name, args, {"rowdicts"}, 1).get<Any>(0)), Any();
    return Object::py_call_method(name, args);
  }

 private:
  List<Str> fieldnames_;
  Any restval_;
  bool raise_extra_ = true;
  Ref<Writer> writer_;
};

}  // namespace csv
}  // namespace py
