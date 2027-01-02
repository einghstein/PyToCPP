// numpy: the bodies of the functions declared in mod_numpy_files.hpp (np.mgrid, files of numbers).
// See PYRT_NUMPY_OBJECT in mod_numpy_core.hpp.
#pragma once

namespace py::numpy {
namespace core {
PYRT_NP Array range_of(const Any& k) {
  auto* s = detail::object_cast<Slice>(k.object());
  if (!s) fail<AttributeError>("'" + type_name(k).to_std() + "' object has no attribute 'step'");
  if (s->stop.is_none()) fail<TypeError>("PyToCPP: a range of np.mgrid or np.r_ needs an end");
  const auto or_ = [](const Any& x, int instead) { return x.is_none() ? Any(instead) : x; };
  return arange(Operand(or_(s->start, 0)), Operand(s->stop), Operand(or_(s->step, 1)), None);
}
PYRT_NP std::vector<Array> ranges_of(const std::vector<Any>& keys, bool open) {
  std::vector<Array> list;
  Kind k = Kind::I64;
  for (const Any& key : keys) {
    list.push_back(range_of(key));
    if (is_float(list.back()->kind)) k = Kind::F64;
  }
  if (keys.size() == 1) return list;
  Dims shape;
  for (const Array& a : list) shape.push(a->shape_[0]);
  for (std::size_t i = 0; i < list.size(); ++i) {
    Dims one;
    for (std::size_t d = 0; d < list.size(); ++d) one.push(d == i ? shape[static_cast<int>(i)] : 1);
    list[i] = list[i]->astype(k)->reshaped(one);
    if (!open) list[i] = broadcast_to(list[i], shape)->copy();
  }
  return list;
}
PYRT_NP Array grid(const nd_grid& g, const std::vector<Any>& keys) {
  if (g.way == nd_grid::Full) {
    std::vector<Array> list = ranges_of(keys, false);
    if (keys.size() == 1) return list[0];
    for (Array& a : list) a = with_axis(a, 0);
    return join(list, 0);
  }
  const bool columns = g.way == nd_grid::Columns;
  std::vector<Array> list;
  int most = columns ? 2 : 1;
  for (const Any& k : keys) {
    if (k.is_str()) fail("PyToCPP: np.r_ and np.c_ with a text among the items are not supported");
    list.push_back(detail::object_cast<Slice>(k.object()) ? range_of(k) : at_least(asarray_of(k), 1));
    most = std::max(most, list.back()->shape_.n);
  }
  for (Array& a : list)                                     // np.c_ puts the new axis last, np.r_ first
    while (a->shape_.n < most) a = with_axis(a, columns ? a->shape_.n : 0);
  return join(list, columns ? most - 1 : 0);
}
}  // namespace core
PYRT_NP Any open_grid::py_getitem(const Any& key) {
  const std::vector<Any> keys = core::keys_of(key);
  std::vector<Array> list = core::ranges_of(keys, true);
  if (keys.size() == 1) return list[0];
  Buffer<Array> out;
  for (const Array& a : list) out.push_back(a);
  return VTuple<Array>::adopt(std::move(out));
}
namespace core {
PYRT_NP Array into(Op op, const Array& out, const Operand& a, const Operand& b) {
  const Dims none{}, p = a.weak ? none : a.a->shape_, q = b.weak ? none : b.a->shape_, shape = broadcast(p, q);
  if (!out->writeable) fail("output array is read-only");
  if (shape == out->shape_) return binary(op, a, b, out.get());
  bool fits = shape.n <= out->shape_.n;                     // numpy repeats the result in a bigger array
  for (int i = 1; fits && i <= shape.n; ++i) fits = shape[shape.n - i] == out->shape_[out->shape_.n - i] || shape[shape.n - i] == 1;
  if (!fits) {
    bool other = shape.n > out->shape_.n;                   // could they be broadcast at all?
    for (int i = 1; other && i <= out->shape_.n; ++i) other = shape[shape.n - i] == out->shape_[out->shape_.n - i] || out->shape_[out->shape_.n - i] == 1;
    if (other) fail("non-broadcastable output operand with shape " + out->shape_.joined() + " doesn't match the broadcast shape " + shape.joined());
    fail("operands could not be broadcast together with shapes " + p.joined() + " " + q.joined() + " " + out->shape_.joined() + " ");
  }
  const Array part = ndarray::make(out->kind, shape);
  binary(op, a, b, part.get());
  assign(*out, part);
  return out;
}
PYRT_NP Array bits_together(const Array& given, const Any& axis, Op op) {
  if (axis.is_none()) return bits_together(given->reshaped({-1}), Any(0), op);
  if (is_float(given->kind)) no_loop(kOpNames[static_cast<int>(op)]);
  if (given->shape_.n == 0) fail<TypeError>("cannot reduce on a scalar");
  const int along = axis_in(int_(axis).to_i64(), given->shape_.n);
  Dims shape = given->shape_, steps = given->strides;
  const std::int64_t n = shape[along], step = steps[along];
  shape.erase(along), steps.erase(along);
  const Array out = ndarray::make(given->kind, shape);
  visit(out->kind, [&](auto t) {
    using T = decltype(t);
    if constexpr (std::is_integral_v<T>) {
      T* to = reinterpret_cast<T*>(out->p);
      for (const VTuple<Int>& at : every_index(shape)) {
        const char* p = given->p;
        int d = 0;
        for (const Int& i : at) p += i.to_i64() * steps[d++];
        T all = op == Op::And ? static_cast<T>(-1) : T(0);
        for (std::int64_t i = 0; i < n; ++i) {
          const T v = *reinterpret_cast<const T*>(p + i * step);
          all = static_cast<T>(op == Op::And ? all & v : op == Op::Or ? all | v : all ^ v);
        }
        *to++ = all;
      }
    }
  });
  return out->scalar_if_0d();
}
PYRT_NP Array best_so_far(const Array& given, const Any& axis, bool most) {
  const Array out = given->copy();
  if (out->shape_.n == 0) fail<TypeError>("cannot accumulate on a scalar");
  const int along = axis_in(int_(axis).to_i64(), out->shape_.n);
  Dims shape = out->shape_, steps = out->strides;
  const std::int64_t n = shape[along], step = steps[along];
  shape.erase(along), steps.erase(along);
  if (n == 0) return out;
  visit(out->kind, [&](auto t) {
    using T = decltype(t);
    for (const VTuple<Int>& at : every_index(shape)) {
      char* p = out->p;
      int d = 0;
      for (const Int& i : at) p += i.to_i64() * steps[d++];
      for (std::int64_t i = 1; i < n; ++i) {
        const T before = *reinterpret_cast<const T*>(p + (i - 1) * step);
        T& now = *reinterpret_cast<T*>(p + i * step);
        if (before != before || (now == now && (most ? before > now : before < now))) now = before;
      }
    }
  });
  return out;
}
}  // namespace core
namespace core {
PYRT_NP std::string npy_bytes(const Any& data) {
  const Array a = asarray_of(data)->copy();
  std::string shape = "(";
  for (int i = 0; i < a->shape_.n; ++i) shape += std::to_string(a->shape_[i]) + (i + 1 < a->shape_.n ? ", " : a->shape_.n == 1 ? "," : "");
  std::string head = "{'descr': '" + dtype::of(a->kind)->str_().to_std() + "', 'fortran_order': False, 'shape': " + shape + "), }";
  if (a->shape_.n) head += std::string(21 - std::min<std::size_t>(21, std::to_string(a->shape_[0]).size()), ' ');   // room to grow, as numpy leaves it
  head += std::string((64 - (10 + head.size() + 1) % 64) % 64, ' ') + "\n";
  std::string out("\x93NUMPY\x01\x00", 8);
  out += static_cast<char>(head.size() & 255);
  out += static_cast<char>(head.size() >> 8);
  out += head;
  out.append(a->p, static_cast<std::size_t>(a->count() * size_of(a->kind)));
  return out;
}
}  // namespace core
PYRT_NP void save(const Any& file, const Any& data) {
  const std::string out = core::npy_bytes(data);
  if (!core::is_path(file)) return void(file.call_method("write", Bytes(out)));
  std::string name = core::path_of(file).to_std();
  if (!name.ends_with(".npy")) name += ".npy";
  const Ref<BinaryFile> f = open_binary(Str(name), "wb");
  f->write(Bytes(out));
  f->close();
}
PYRT_NP Array load(const Any& file) {
  Bytes data;
  if (core::is_path(file)) {
    const Ref<BinaryFile> f = open_binary(core::path_of(file), "rb");
    data = f->read();
    f->close();
  } else data = cast<Bytes>(file.call_method("read"));
  if (data.view().starts_with("PK")) fail("PyToCPP: np.load: this is a .npz file, which the translator could not see: write the name as a text ending in .npz");
  return core::npy_array(data.view());
}
namespace core {
PYRT_NP Array npy_array(std::string_view s) {
  if (s.empty()) fail<EOFError>("No data left in file");
  if (!s.starts_with("\x93NUMPY")) fail("This file contains pickled (object) data. If you trust the file you can load it unsafely using the `allow_pickle=` keyword argument or `pickle.load()`.");
  const auto byte = [&](std::size_t i) { return i < s.size() ? static_cast<std::size_t>(static_cast<unsigned char>(s[i])) : 0; };
  const bool longer = byte(6) > 1;
  const std::size_t from = longer ? 12 : 10, size = byte(8) + (byte(9) << 8) + (longer ? (byte(10) << 16) + (byte(11) << 24) : 0);
  if (s.size() < from + size) fail("EOF: reading array header, expected " + std::to_string(size) + " bytes got " + std::to_string(s.size() - std::min(s.size(), from)));
  const std::string_view head = s.substr(from, size);
  const auto after = [&](std::string_view key) {
    const std::size_t at = head.find(key);
    if (at == std::string_view::npos) fail("Cannot parse header: " + std::string(head));
    return head.substr(at + key.size());
  };
  std::string_view type = after("'descr': '");
  type = type.substr(0, type.find('\''));
  if (type.starts_with(">")) fail("PyToCPP: np.load of numbers in big-endian order is not supported");
  const Kind k = core::to_kind(Any(Str(type)));
  const bool fortran = after("'fortran_order': ").starts_with("True");
  Dims shape;
  std::string_view sizes = after("'shape': (");
  sizes = sizes.substr(0, sizes.find(')'));
  for (std::size_t i = 0; i < sizes.size();) {
    if (!std::isdigit(static_cast<unsigned char>(sizes[i]))) { ++i; continue; }
    std::int64_t n = 0;
    for (; i < sizes.size() && std::isdigit(static_cast<unsigned char>(sizes[i])); ++i) n = n * 10 + (sizes[i] - '0');
    shape.push(n);
  }
  if (fortran) std::reverse(shape.v, shape.v + shape.n);
  Array out = ndarray::make(k, shape);
  const std::size_t bytes = static_cast<std::size_t>(out->count() * size_of(k));
  if (s.size() - from - size < bytes)
    fail("cannot reshape array of size " + std::to_string((s.size() - from - size) / static_cast<std::size_t>(size_of(k))) + " into shape " + shape.joined());
  if (bytes) std::memcpy(out->p, s.data() + from + size, bytes);
  return fortran ? out->T() : out;
}
}  // namespace core
PYRT_NP void savetxt(const Any& file, const Any& data, const Any& fmt, const Str& delimiter, const Str& newline,
                    const Str& header, const Str& footer, const Str& comments) {
  Array a = asarray_of(data);
  if (a->shape_.n == 0 || a->shape_.n > 2) fail("Expected 1D or 2D array, got " + std::to_string(a->shape_.n) + "D array instead");
  if (a->shape_.n == 1) a = a->reshaped({-1, 1});
  const std::int64_t columns = a->shape_[1];
  std::vector<Str> formats;
  bool whole = false;                                       // one format for the whole line
  if (fmt.is_str()) {
    const std::string f = fmt.as_str().to_std();
    const std::int64_t n = std::count(f.begin(), f.end(), '%');
    whole = n > 1;
    if (whole && n != columns) fail<ValueError>("fmt has wrong number of % formats:  " + f);
    formats.assign(whole ? 1 : static_cast<std::size_t>(columns), fmt.as_str());
  } else {
    for (Any f : fmt) formats.push_back(cast<Str>(f));
    if (static_cast<std::int64_t>(formats.size()) != columns) fail<AttributeError>("fmt has wrong shape.  " + str(fmt).to_std());
  }
  std::string out;
  const auto comment = [&](const Str& text) {
    if (text.view().empty()) return;
    std::string s = comments.to_std();
    for (char c : text.view()) {
      s += c;
      if (c == '\n') s += comments.view();
    }
    out += s + newline.to_std();
  };
  comment(header);
  for (std::int64_t i = 0; i < a->shape_[0]; ++i) {
    List<Any> row = List<Any>::make();
    for (std::int64_t j = 0; j < columns; ++j) row.append(a->item_at(a->p + i * a->strides[0] + j * a->strides[1]));
    if (whole) out += str(mod(Any(formats[0]), Any(VTuple<Any>::make(row)))).view();
    else
      for (std::int64_t j = 0; j < columns; ++j) {
        if (j) out += delimiter.view();
        out += str(mod(Any(formats[static_cast<std::size_t>(j)]), row[Int(j)])).view();
      }
    out += newline.view();
  }
  comment(footer);
  if (!core::is_path(file)) return void(file.call_method("write", Str(out)));
  const Ref<TextFile> f = py::open(core::path_of(file), "w");
  f->write(Str(out));
  f->close();
}
PYRT_NP Array loadtxt(const Any& file, const Any& type, const Any& comments, const Any& delimiter, const Int& skiprows,
                     const Any& usecols, bool unpack, const Int& ndmin, const Any& max_rows) {
  const Kind k = core::to_kind(type);
  Any lines = file;
  Ref<TextFile> f;
  if (core::is_path(file)) {
    const Str name = core::path_of(file);
    try {
      f = py::open(name, "r");
    } catch (const Raised& r) {
      if (!r.is<FileNotFoundError>()) throw;
      fail<FileNotFoundError>(name.to_std() + " not found.");
    }
    lines = Any(f);
  }
  std::vector<std::int64_t> chosen;
  if (!usecols.is_none()) {
    if (usecols.is_int()) chosen.push_back(int_(usecols).to_i64());
    else
      for (Any c : usecols) chosen.push_back(int_(c).to_i64());
  }
  List<Any> values = List<Any>::make();
  std::int64_t row = 0, line_number = 0, columns = -1, most = max_rows.is_none() ? -1 : int_(max_rows).to_i64();
  for (Any line : lines) {
    if (line_number++ < skiprows.to_i64()) continue;
    if (most >= 0 && row >= most) break;
    std::string s = line.is_str() ? line.as_str().to_std() : cast<Bytes>(line).decode().to_std();
    if (!comments.is_none())
      if (const std::size_t at = s.find(cast<Str>(comments).view()); at != std::string::npos) s.resize(at);
    while (!s.empty() && (s.back() == '\n' || s.back() == '\r')) s.pop_back();
    const auto space = [](char c) { return c == ' ' || (c >= '\t' && c <= '\r'); };
    std::vector<std::string> parts;
    if (delimiter.is_none()) {
      for (std::size_t i = 0; i < s.size();) {
        if (space(s[i])) { ++i; continue; }
        const std::size_t from = i;
        while (i < s.size() && !space(s[i])) ++i;
        parts.push_back(s.substr(from, i - from));
      }
    } else if (!s.empty()) {
      const std::string by = cast<Str>(delimiter).to_std();
      if (by.size() != 1) fail<TypeError>("Text reading control character must be a single unicode character or None; but got: " + repr(delimiter).to_std());
      std::size_t from = 0;
      for (std::size_t at; (at = s.find(by, from)) != std::string::npos; from = at + 1) parts.push_back(s.substr(from, at - from));
      parts.push_back(s.substr(from));
    }
    if (parts.empty()) continue;
    const std::int64_t n = static_cast<std::int64_t>(parts.size());
    if (chosen.empty() && columns >= 0 && n != columns)
      fail("the number of columns changed from " + std::to_string(columns) + " to " + std::to_string(n) + " at row " + std::to_string(row + 1) +
           "; use `usecols` to select a subset and avoid this error");
    if (chosen.empty()) columns = n;
    const auto read = [&](std::int64_t c) {
      const std::int64_t at = c < 0 ? c + n : c;
      if (at < 0 || at >= n) fail("invalid column index " + std::to_string(c) + " at row " + std::to_string(row + 1) + " with " + std::to_string(n) + " columns");
      const Str text(parts[static_cast<std::size_t>(at)]);
      try {
        if (is_float(k)) return values.append(Any(float_(text)));
        try {
          return values.append(Any(int_(text)));
        } catch (const Raised& r) {
          if (!r.is<ValueError>()) throw;
          return values.append(Any(int_(float_(text))));
        }
      } catch (const Raised& r) {
        if (!r.is<ValueError>()) throw;
        fail("could not convert string " + repr(text).to_std() + " to " + name_of(k) + " at row " + std::to_string(row) + ", column " + std::to_string(at + 1) + ".");
      }
    };
    if (chosen.empty())
      for (std::int64_t c = 0; c < n; ++c) read(c);
    else
      for (std::int64_t c : chosen) read(c);
    ++row;
  }
  if (f.get()) f->close();
  Array a = array_of(values, Any(dtype::of(k)));
  const int least = static_cast<int>(ndmin.to_i64());
  if (row == 0) return least == 2 ? a->reshaped({0, 1}) : a;
  if (!chosen.empty()) columns = static_cast<std::int64_t>(chosen.size());
  a = a->reshaped({row, columns});
  if (usecols.is_int() && least < 2) a = a->reshaped({-1});
  Dims s;                                                   // axes of size one go, but ndmin of them stay
  if (a->shape_.n > least)
    for (int i = 0; i < a->shape_.n; ++i)
      if (a->shape_[i] != 1) s.push(a->shape_[i]);
  if (a->shape_.n > least) {
    while (s.n < least) s.insert(0, 1);
    a = a->reshaped(s);
  }
  return unpack ? a->T() : a;
}
}  // namespace py::numpy
