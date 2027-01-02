// numpy: the bodies of the functions declared in mod_numpy_core.hpp (indexing, reading and printing arrays).
// See PYRT_NUMPY_OBJECT in mod_numpy_core.hpp.
#pragma once

namespace py::numpy {
PYRT_NP const char* name_of(Kind k) {
  static constexpr const char* kNames[] = {"bool", "int8", "int16", "int32", "int64", "uint8", "uint16", "uint32", "uint64",
                                           "float32", "float64"};
  return kNames[static_cast<int>(k)];
}
namespace core {
PYRT_NP bool read_kind(const Any& x, Kind& k) {
  if (auto* d = detail::object_cast<dtype>(x.object())) return k = d->kind, true;
  if (auto* t = detail::object_cast<ScalarType>(x.object())) return k = t->kind(), true;
  if (x.is_str()) {
    std::string s(x.as_str().view());
    if (!s.empty() && (s[0] == '<' || s[0] == '=' || s[0] == '|')) s.erase(0, 1);
    static constexpr std::pair<const char*, Kind> kOther[] = {
        {"float", Kind::F64}, {"double", Kind::F64}, {"d", Kind::F64}, {"f8", Kind::F64}, {"single", Kind::F32}, {"f", Kind::F32},
        {"f4", Kind::F32}, {"int", Kind::I64}, {"i8", Kind::I64}, {"l", Kind::I64}, {"q", Kind::I64}, {"i4", Kind::I32}, {"i", Kind::I32},
        {"i2", Kind::I16}, {"h", Kind::I16}, {"i1", Kind::I8}, {"b", Kind::I8}, {"uint", Kind::U64}, {"u8", Kind::U64}, {"L", Kind::U64},
        {"u4", Kind::U32}, {"I", Kind::U32}, {"u2", Kind::U16}, {"H", Kind::U16}, {"u1", Kind::U8}, {"B", Kind::U8},
        {"?", Kind::Bool}, {"b1", Kind::Bool}, {"bool_", Kind::Bool}};
    for (int i = 0; i < kKinds; ++i)
      if (s == name_of(static_cast<Kind>(i))) return k = static_cast<Kind>(i), true;
    for (const auto& [name, kind] : kOther)
      if (s == name) return k = kind, true;
    return false;
  }
  if (Object* o = x.object(); o && o->py_class()) {         // float, int, bool: Python's own classes
    if (type_is(Any(1.0), x)) return k = Kind::F64, true;
    if (type_is(Any(true), x)) return k = Kind::Bool, true;
    if (type_is(Any(Int(1)), x)) return k = Kind::I64, true;
  }
  return false;
}
PYRT_NP Kind to_kind(const Any& x) {
  Kind k;
  if (read_kind(x, k)) return k;
  if (x.is_none()) return Kind::F64;
  if (x.is_str()) fail<TypeError>("data type '" + x.as_str().to_std() + "' not understood, or PyToCPP's numpy does not have it");
  fail<TypeError>("Cannot interpret '" + repr(x).to_std() + "' as a data type, or PyToCPP's numpy does not have it");
}
}  // namespace core
PYRT_NP bool dtype::py_eq(const Any& other) {
  Kind k;
  if (auto* t = detail::object_cast<ScalarType>(other.object())) return t->mask == 1u << static_cast<int>(kind);
  return core::read_kind(other, k) && k == kind;
}
PYRT_NP Array ndarray::astype(Kind to) const {
  Array out = make(to, shape_);
  out->scalar = scalar;
  if (to == kind && contiguous()) {
    if (std::int64_t n = count()) std::memcpy(out->p, p, static_cast<std::size_t>(n * size_of(kind)));
    return out;
  }
  loop<2>(shape_, {&out->strides, &strides}, {out->p, p}, [&](std::array<char*, 2> at, std::array<std::int64_t, 2> by, std::int64_t n) {
    visit(kind, [&](auto s) {
      visit(to, [&](auto t) {
        using S = decltype(s);
        using T = decltype(t);
        for (std::int64_t i = 0; i < n; ++i)
          *reinterpret_cast<T*>(at[0] + i * by[0]) = cast_number<T>(*reinterpret_cast<const S*>(at[1] + i * by[1]));
      });
    });
  });
  return out;
}
PYRT_NP Dims broadcast(const Dims& a, const Dims& b) {
  Dims out;
  out.n = std::max(a.n, b.n);
  for (int i = 1; i <= out.n; ++i) {
    const std::int64_t x = i <= a.n ? a[a.n - i] : 1, y = i <= b.n ? b[b.n - i] : 1;
    if (x != y && x != 1 && y != 1) fail("operands could not be broadcast together with shapes " + a.joined() + " " + b.joined() + " ");
    out[out.n - i] = x == 1 ? y : x;
  }
  return out;
}
PYRT_NP Dims steps_in(const ndarray& a, const Dims& shape) {
  Dims out;
  out.n = shape.n;
  const int extra = shape.n - a.shape_.n;
  for (int i = 0; i < shape.n; ++i) out[i] = i < extra || a.shape_[i - extra] == 1 ? 0 : a.strides[i - extra];
  return out;
}
PYRT_NP Array broadcast_to(const Array& a, const Dims& shape) {
  bool fits = a->shape_.n <= shape.n;
  for (int i = 1; fits && i <= a->shape_.n; ++i)
    fits = a->shape_[a->shape_.n - i] == 1 || a->shape_[a->shape_.n - i] == shape[shape.n - i];
  if (!fits)
    fail("operands could not be broadcast together with remapped shapes [original->remapped]: " + a->shape_.joined() +
         "  and requested shape " + shape.joined());
  Array out = a->view(a->p, shape, steps_in(*a, shape));
  out->writeable = false;
  return out;
}
namespace core {
PYRT_NP Kind joined_kind(Kind a, Kind b) {
  if (a == b) return a;
  if (a > b) std::swap(a, b);
  if (a == Kind::Bool) return b;
  if (b == Kind::F64) return b;
  if (b == Kind::F32) return size_of(a) <= 2 ? Kind::F32 : Kind::F64;
  if (is_unsigned(a) == is_unsigned(b)) return size_of(a) > size_of(b) ? a : b;
  // a is signed, b is unsigned
  if (size_of(a) > size_of(b)) return a;
  switch (b) {
    case Kind::U8: return Kind::I16;
    case Kind::U16: return Kind::I32;
    case Kind::U32: return Kind::I64;
    default: return Kind::F64;
  }
}
PYRT_NP void saw(Found& f, int depth, Kind k) {
  if (f.closed && f.shape.n != depth) ragged(f.shape, std::min<std::size_t>(depth, f.shape.n));
  if (!f.closed && f.shape.n != depth) ragged(f.shape, std::min<std::size_t>(depth, f.shape.n));
  f.closed = true;
  f.kind = f.kind < 0 ? static_cast<int>(k) : static_cast<int>(joined_kind(static_cast<Kind>(f.kind), k));
}
PYRT_NP void saw_length(Found& f, int depth, std::int64_t n) {
  if (depth < f.shape.n) {
    if (f.shape[depth] != n) ragged(f.shape, depth);
  } else if (f.closed) ragged(f.shape, depth);
  else f.shape.push(n);
}
PYRT_NP void look_any(const Any& x, int depth, Found& f) {
  if (x.is_bool()) return saw(f, depth, Kind::Bool);
  if (x.is_int()) return saw(f, depth, Kind::I64);
  if (x.is_float()) return saw(f, depth, Kind::F64);
  if (auto* a = detail::object_cast<ndarray>(x.object())) return look_array(*a, depth, f);
  if (Object* o = x.object(); o && (is_plain_list(x) || o->py_is_tuple() || o->py_type_name() == "tuple" || o->py_type_name() == "range")) {
    saw_length(f, depth, len(x).to_i64());
    for (Any item : x) look_any(item, depth + 1, f);
    return;
  }
  fail<TypeError>("PyToCPP's numpy cannot make an array of '" + type_name(x).to_std() + "' objects: only of numbers and bools");
}
PYRT_NP void put_array(const ndarray& a, Kind k, char*& at) {
  const Array same = a.astype(k);
  const std::int64_t bytes = a.count() * size_of(k);
  if (bytes) std::memcpy(at, same->p, static_cast<std::size_t>(bytes));
  at += bytes;
}
PYRT_NP void put_any(const Any& x, Kind k, char*& at) {
  if (x.is_bool()) return put_number(static_cast<std::int64_t>(x.as_bool()), k, at);
  if (x.is_int()) return put_number(x.as_int().to_i64(), k, at);
  if (x.is_float()) return put_number(x.as_float(), k, at);
  if (auto* a = detail::object_cast<ndarray>(x.object())) return put_array(*a, k, at);
  for (Any item : x) put_any(item, k, at);
}
}  // namespace core
PYRT_NP Array ndarray::reshaped(Dims want) const {
  std::int64_t known = 1;
  int open = -1;
  for (int i = 0; i < want.n; ++i) {
    if (want[i] < 0) {
      if (open >= 0) fail("can only specify one unknown dimension");
      open = i;
    } else known *= want[i];
  }
  const std::string asked = want.joined();
  if (open >= 0) want[open] = known ? count() / known : 0;
  if (want.product() != count() || (open >= 0 && known == 0))
    fail("cannot reshape array of size " + std::to_string(count()) + " into shape " + asked);
  const Array self(const_cast<ndarray*>(this));
  Array from = contiguous() && shape_.n > 0 ? self : copy();
  Dims steps;
  std::int64_t step = size_of(kind);
  steps.n = want.n;
  for (int i = want.n - 1; i >= 0; --i) steps[i] = step, step *= want[i];
  if (from.get() != this) {                                 // new memory: nobody else holds it
    if (want.n && !from->memory) {
      Array out = make(kind, want);
      std::memcpy(out->p, from->p, static_cast<std::size_t>(size_of(kind)));
      return out;
    }
    from->shape_ = want, from->strides = steps, from->scalar = false;
    return from;
  }
  return from->view(p, want, steps);
}
namespace core {
PYRT_NP void add_array(Items& items, const Array& a) {
  if (a->kind == Kind::Bool) {
    if (a->shape_.n == 0) fail<IndexError>("PyToCPP: indexing with a single bool is not supported");
    return items.push_back({Item::List, 0, {}, a});
  }
  if (is_float(a->kind)) {
    if (a->shape_.n == 0) bad_index();
    if (a->count() == 0) return items.push_back({Item::List, 0, {}, a->astype(Kind::I64)});   // a[[]]
    fail<IndexError>("arrays used as indices must be of integer (or boolean) type");
  }
  if (a->shape_.n == 0) return items.push_back({Item::Number, a->item_at(a->p).as_int().to_i64()});
  items.push_back({Item::List, 0, {}, a->astype(Kind::I64)});
}
PYRT_NP std::vector<Array> nonzero_of(const ndarray& a) {
  const Array flags = a.astype(Kind::Bool);
  if (a.shape_.n == 1 || a.shape_.n == 2) {                 // the usual ones: counted first, then written without a question
    const bool* f = reinterpret_cast<const bool*>(flags->p);
    const std::int64_t all = a.count(), width = a.shape_[a.shape_.n - 1];
    std::int64_t n = 0;
    for (std::int64_t k = 0; k < all; ++k) n += f[k];
    std::vector<Array> out;
    for (int d = 0; d < a.shape_.n; ++d) out.push_back(ndarray::make(Kind::I64, {n}));
    std::int64_t *last = reinterpret_cast<std::int64_t*>(out.back()->p), *first = a.shape_.n == 2 ? reinterpret_cast<std::int64_t*>(out[0]->p) : nullptr;
    std::int64_t at = 0;
    for (std::int64_t row = 0, k = 0; at < n; ++row) {
      const std::int64_t from = at;
      for (std::int64_t i = 0; i < width && at < n; ++i, ++k) last[at] = i, at += f[k];
      if (first) std::fill(first + from, first + at, row);
    }
    return out;
  }
  std::vector<std::vector<std::int64_t>> found(static_cast<std::size_t>(a.shape_.n));
  std::int64_t index[kMaxDims] = {};
  for (std::int64_t k = 0, n = a.count(); k < n; ++k) {
    if (reinterpret_cast<const bool*>(flags->p)[k])
      for (int d = 0; d < a.shape_.n; ++d) found[d].push_back(index[d]);
    for (int d = a.shape_.n - 1; d >= 0 && ++index[d] == a.shape_[d]; --d) index[d] = 0;
  }
  std::vector<Array> out;
  for (const auto& f : found) {
    Array x = ndarray::make(Kind::I64, {static_cast<std::int64_t>(f.size())});
    if (!f.empty()) std::memcpy(x->p, f.data(), f.size() * 8);
    out.push_back(x);
  }
  return out;
}
PYRT_NP Place find(ndarray& a, Items items) {
  int used = 0, rest = -1;
  bool lists = false;
  Items all;
  for (Item& item : items) {
    if (item.type == Item::Rest) {
      if (rest >= 0) fail<IndexError>("an index can only have a single ellipsis ('...')");
      rest = static_cast<int>(all.size());
      all.push_back(item);
    } else if (item.type == Item::List && item.list->kind == Kind::Bool) {
      const Dims& s = item.list->shape_;
      if (used + s.n > a.shape_.n)
        fail<IndexError>("too many indices for array: array is " + std::to_string(a.shape_.n) + "-dimensional, but " +
                         std::to_string(used + s.n) + " were indexed");
      if (rest < 0)
        for (int d = 0; d < s.n; ++d)
          if (s[d] != a.shape_[used + d])
            fail<IndexError>("boolean index did not match indexed array along axis " + std::to_string(used + d) + "; size of axis is " +
                             std::to_string(a.shape_[used + d]) + " but size of corresponding boolean axis is " + std::to_string(s[d]));
      for (const Array& x : nonzero_of(*item.list)) all.push_back({Item::List, 0, {}, x});
      used += s.n;
      lists = true;
    } else {
      used += item.type != Item::New;
      lists |= item.type == Item::List;
      all.push_back(item);
    }
  }
  if (used > a.shape_.n)
    fail<IndexError>("too many indices for array: array is " + std::to_string(a.shape_.n) + "-dimensional, but " + std::to_string(used) +
                     " were indexed");
  if (rest < 0) rest = static_cast<int>(all.size()), all.push_back({Item::Rest});
  char* at = a.p;
  Dims shape, steps;
  struct Listed { Array list; std::int64_t step, size; int axis; };
  std::vector<Listed> listed;
  int axis = 0, place = -1, last_end = -1;
  bool apart = false;
  for (std::size_t i = 0; i < all.size(); ++i) {
    const Item& item = all[i];
    switch (item.type) {
      case Item::Number:
        if (!lists) {
          at += in_axis(item.number, a.shape_[axis], axis) * a.strides[axis];
          ++axis;
          break;
        }
        [[fallthrough]];                                    // beside a list, a number counts as one too
      case Item::List:
        if (place < 0) place = shape.n;
        else if (last_end != static_cast<int>(i)) apart = true;
        last_end = static_cast<int>(i) + 1;
        listed.push_back({item.type == Item::List ? item.list : ndarray::number(item.number), a.strides[axis], a.shape_[axis], axis});
        ++axis;
        break;
      case Item::Range: {
        const SliceRange r = item.range->resolve(a.shape_[axis]);
        const std::int64_t n = r.count;
        shape.push(n);
        at += n ? r.start * a.strides[axis] : 0;
        steps.push(r.step * a.strides[axis]);
        ++axis;
        break;
      }
      case Item::New:
        shape.push(1), steps.push(0);
        break;
      case Item::Rest:
        for (int left = a.shape_.n - used; left > 0; --left, ++axis) shape.push(a.shape_[axis]), steps.push(a.strides[axis]);
        break;
    }
  }
  Place out;
  out.view = a.view(at, shape, steps);
  if (listed.empty()) return out;
  out.listed = true;
  if (apart) place = 0;
  Dims together;
  for (const Listed& l : listed) {
    Dims next;
    next.n = std::max(together.n, l.list->shape_.n);
    for (int i = 1; i <= next.n; ++i) {
      const std::int64_t x = i <= together.n ? together[together.n - i] : 1, y = i <= l.list->shape_.n ? l.list->shape_[l.list->shape_.n - i] : 1;
      if (x != y && x != 1 && y != 1) {
        std::string shapes;
        for (const Listed& k : listed) shapes += k.list->shape_.joined() + " ";
        fail<IndexError>("shape mismatch: indexing arrays could not be broadcast together with shapes " + shapes);
      }
      next[next.n - i] = x == 1 ? y : x;
    }
    together = next;
  }
  std::vector<std::int64_t> sums(static_cast<std::size_t>(together.product()), 0);
  for (const Listed& l : listed) {
    const Dims by = steps_in(*l.list, together);
    std::int64_t* sum = sums.data();
    std::int64_t index[kMaxDims] = {};
    const char* q = l.list->p;
    for (std::size_t k = 0; k < sums.size(); ++k) {
      sum[k] += in_axis(*reinterpret_cast<const std::int64_t*>(q), l.size, l.axis) * l.step;
      for (int d = together.n - 1; d >= 0; --d) {
        q += by[d];
        if (++index[d] < together[d]) break;
        q -= by[d] * together[d];
        index[d] = 0;
      }
    }
  }
  // the shape: what is before the lists, the lists together, what comes after
  Dims before, after;
  for (int i = 0; i < shape.n; ++i) (i < place ? before : after).push(shape[i]);
  for (int i = 0; i < before.n; ++i) out.shape.push(before[i]);
  for (int i = 0; i < together.n; ++i) out.shape.push(together[i]);
  for (int i = 0; i < after.n; ++i) out.shape.push(after[i]);
  const auto offsets_of = [&](int from, int to) {
    std::vector<std::int64_t> all_of{0};
    for (int d = from; d < to; ++d) {
      std::vector<std::int64_t> next;
      next.reserve(all_of.size() * static_cast<std::size_t>(shape[d]));
      for (std::int64_t o : all_of)
        for (std::int64_t i = 0; i < shape[d]; ++i) next.push_back(o + i * steps[d]);
      all_of = std::move(next);
    }
    return all_of;
  };
  const std::vector<std::int64_t> front = offsets_of(0, place), back = offsets_of(place, shape.n);
  out.offsets.reserve(front.size() * sums.size() * back.size());
  for (std::int64_t f : front)
    for (std::int64_t s : sums)
      for (std::int64_t b : back) out.offsets.push_back(f + s + b);
  return out;
}
// a[mask], a mask of the shape of a: the most usual list of places
inline bool only_mask(const ndarray& a, const Items& items) {
  return items.size() == 1 && items[0].type == Item::List && items[0].list->kind == Kind::Bool && a.shape_.n && items[0].list->shape_ == a.shape_;
}
inline Array chosen(const ndarray& a, const ndarray& mask) {
  std::int64_t n = 0;
  loop<1>(a.shape_, {&mask.strides}, {mask.p}, [&n](std::array<char*, 1> at, std::array<std::int64_t, 1> by, std::int64_t m) {
    if (by[0] == 1) for (std::int64_t i = 0; i < m; ++i) n += at[0][i] != 0;
    else for (std::int64_t i = 0; i < m; ++i) n += at[0][i * by[0]] != 0;
  });
  Array out = ndarray::make(a.kind, {n});
  visit(a.kind, [&](auto t) {
    using T = decltype(t);
    T *to = reinterpret_cast<T*>(out->p), *const end = to + n;
    loop<2>(a.shape_, {&a.strides, &mask.strides}, {a.p, mask.p}, [&](std::array<char*, 2> at, std::array<std::int64_t, 2> by, std::int64_t m) {
      for (std::int64_t i = 0; i < m && to < end; ++i) {
        *to = *reinterpret_cast<const T*>(at[0] + i * by[0]);
        to += at[1][i * by[1]] != 0;
      }
    });
  });
  return out;
}
// a[places]: whole rows.  Nothing if the key is another one.
inline Array rows_at(ndarray& a, const Items& items) {
  if (items.size() != 1 || items[0].type != Item::List || a.shape_.n == 0) return {};
  Array list = items[0].list;
  if (list->kind == Kind::Bool) {
    if (list->shape_.n != 1 || list->shape_[0] != a.shape_[0]) return {};
    list = nonzero_of(*list)[0];
  }
  if (list->kind != Kind::I64 || list->shape_.n + a.shape_.n - 1 > kMaxDims) return {};
  Dims row = a.shape_, steps = a.strides, shape = list->shape_;
  row.erase(0), steps.erase(0);
  for (int i = 0; i < row.n; ++i) shape.push(row[i]);
  if (!a.view(a.p, row, steps)->contiguous()) return {};
  if (!list->contiguous()) list = list->copy();
  Array out = ndarray::make(a.kind, shape);
  const std::int64_t n = list->count(), size = a.shape_[0], by = a.strides[0], wide = row.product() * size_of(a.kind);
  const std::int64_t* at = reinterpret_cast<const std::int64_t*>(list->p);
  if (row.n == 0)
    visit(a.kind, [&](auto t) {
      using T = decltype(t);
      T* to = reinterpret_cast<T*>(out->p);
      for (std::int64_t i = 0; i < n; ++i) to[i] = *reinterpret_cast<const T*>(a.p + in_axis(at[i], size, 0) * by);
    });
  else
    for (std::int64_t i = 0; i < n; ++i) {
      const char* from = a.p + in_axis(at[i], size, 0) * by;
      if (wide) std::memcpy(out->p + i * wide, from, static_cast<std::size_t>(wide));
    }
  return out;
}
PYRT_NP Array taken(ndarray& a, Items items) {
  if (only_mask(a, items)) return chosen(a, *items[0].list);
  if (Array rows = rows_at(a, items); rows.get()) return rows;
  bool numbers = static_cast<int>(items.size()) == a.shape_.n;
  for (const Item& i : items) numbers &= i.type == Item::Number;
  Place place = find(a, std::move(items));
  if (!place.listed) return numbers ? a.element(place.view->p) : place.view;
  Array out = ndarray::make(a.kind, place.shape);
  const char* from = place.view->p;
  visit(a.kind, [&](auto t) {
    using T = decltype(t);
    T* to = reinterpret_cast<T*>(out->p);
    for (std::size_t i = 0; i < place.offsets.size(); ++i) to[i] = *reinterpret_cast<const T*>(from + place.offsets[i]);
  });
  return out;
}
PYRT_NP void assign(ndarray& a, const Array& value) {        // a[...] = value
  Array v = value;
  while (v->shape_.n > a.shape_.n && v->shape_[0] == 1) {
    Dims s = v->shape_, t = v->strides;
    s.erase(0), t.erase(0);
    v = v->view(v->p, s, t);
  }
  bool fits = v->shape_.n <= a.shape_.n;
  for (int i = 1; fits && i <= v->shape_.n; ++i)
    fits = v->shape_[v->shape_.n - i] == 1 || v->shape_[v->shape_.n - i] == a.shape_[a.shape_.n - i];
  if (!fits) fail("could not broadcast input array from shape " + value->shape_.joined() + " into shape " + a.shape_.joined());
  if (v->base.get() && (v->base.get() == &a || v->base.get() == a.base.get())) v = v->copy();   // a[1:] = a[:-1]
  else if (v.get() == a.base.get()) v = v->copy();
  const Dims steps = steps_in(*v, a.shape_);
  visit(a.kind, [&](auto t) {
    using T = decltype(t);
    loop<2>(a.shape_, {&a.strides, &steps}, {a.p, v->p}, [](std::array<char*, 2> at, std::array<std::int64_t, 2> by, std::int64_t n) {
      for (std::int64_t i = 0; i < n; ++i) *reinterpret_cast<T*>(at[0] + i * by[0]) = *reinterpret_cast<const T*>(at[1] + i * by[1]);
    });
  });
}
PYRT_NP void store(ndarray& a, Items items, const Array& value) {
  if (a.scalar) fail<TypeError>(std::string("'numpy.") + name_of(a.kind) + "' object does not support item assignment");
  if (!a.writeable) read_only();
  if (value->shape_.n == 0 && value->kind == a.kind && only_mask(a, items)) {               // a[a < 0] = 0
    const Array mask = items[0].list->base.get() || items[0].list.get() == &a ? items[0].list->copy() : items[0].list;
    return visit(a.kind, [&](auto t) {
      using T = decltype(t);
      const T v = value->template at<T>();
      loop<2>(a.shape_, {&a.strides, &mask->strides}, {a.p, mask->p}, [v](std::array<char*, 2> at, std::array<std::int64_t, 2> by, std::int64_t m) {
        for (std::int64_t i = 0; i < m; ++i)
          if (at[1][i * by[1]]) *reinterpret_cast<T*>(at[0] + i * by[0]) = v;
      });
    });
  }
  if (value->shape_.n == 1 && only_mask(a, items)) {        // a[m] = b[m]: one value after the other
    const Array mask = items[0].list->base.get() || items[0].list.get() == &a ? items[0].list->copy() : items[0].list;
    std::int64_t n = 0;
    for (std::int64_t i = 0, all = mask->count(); mask->contiguous() && i < all; ++i) n += reinterpret_cast<const bool*>(mask->p)[i];
    if (mask->contiguous() && n == value->shape_[0]) {
      const Array v = value->kind == a.kind && !value->base.get() && value.get() != &a ? value : value->copy();
      return visit(a.kind, [&](auto t) {
        using T = decltype(t);
        const T* from = reinterpret_cast<const T*>(v->p);
        loop<2>(a.shape_, {&a.strides, &mask->strides}, {a.p, mask->p}, [&from](std::array<char*, 2> at, std::array<std::int64_t, 2> by, std::int64_t m) {
          for (std::int64_t i = 0; i < m; ++i)
            if (at[1][i * by[1]]) *reinterpret_cast<T*>(at[0] + i * by[0]) = *from++;
        });
      });
    }
  }
  if (a.shape_.n == 1 && items.size() == 1 && items[0].type == Item::List && items[0].list->kind == Kind::I64 && value->kind == a.kind &&
      (value->shape_.n == 0 || value->shape_ == items[0].list->shape_)) {                 // a[places] = 0, a[places] = values
    const Array list = items[0].list->copy(), v = value->copy();
    const std::int64_t n = list->count(), size = a.shape_[0], by = a.strides[0], next = value->shape_.n ? 1 : 0;
    std::int64_t* at = reinterpret_cast<std::int64_t*>(list->p);
    for (std::int64_t i = 0; i < n; ++i) at[i] = in_axis(at[i], size, 0) * by;
    return visit(a.kind, [&](auto t) {
      using T = decltype(t);
      const T* from = reinterpret_cast<const T*>(v->p);
      for (std::int64_t i = 0; i < n; ++i) *reinterpret_cast<T*>(a.p + at[i]) = from[i * next];
    });
  }
  Place place = find(a, std::move(items));
  if (!place.listed) return assign(*place.view, value);
  Array v = value;
  const std::int64_t n = static_cast<std::int64_t>(place.offsets.size());
  bool fits = v->shape_.n <= place.shape.n;
  for (int i = 1; fits && i <= v->shape_.n; ++i)
    fits = v->shape_[v->shape_.n - i] == 1 || v->shape_[v->shape_.n - i] == place.shape[place.shape.n - i];
  if (!fits) {
    if (place.shape.n == 1 && v->shape_.n == 1)
      fail("NumPy boolean array indexing assignment cannot assign " + std::to_string(v->count()) + " input values to the " +
           std::to_string(n) + " output values where the mask is true");
    fail("shape mismatch: value array of shape " + v->shape_.joined() + " could not be broadcast to indexing result of shape " +
         place.shape.joined());
  }
  v = broadcast_to(v, place.shape)->copy();
  visit(a.kind, [&](auto t) {
    using T = decltype(t);
    const T* from = reinterpret_cast<const T*>(v->p);
    for (std::int64_t i = 0; i < n; ++i) *reinterpret_cast<T*>(place.view->p + place.offsets[i]) = from[i];
  });
}
}  // namespace core
PYRT_NP Iter<Any> ndarray::py_iter() {
  List<Any> rows = List<Any>::make();
  Cursor c = py_cursor();
  for (Array row; c.step(row);) rows.append(Any(row));
  return Iter<Any>(rows);
}
namespace core {
PYRT_NP std::string array_text(const ndarray& a, const std::string& separator, std::size_t prefix, std::size_t suffix) {
  if (a.count() == 0) return "[]";
  const PrintOptions& o = print_options();
  return visit(a.kind, [&](auto t) {
    ArrayText<decltype(t)> text{a, separator, a.count() > o.threshold, o.edgeitems};
    std::vector<decltype(t)> values;
    text.collect(a.p, 0, values);
    text.format.measure(values);
    return text.build(a.p, 0, std::string(prefix + 1, ' '), o.linewidth - static_cast<std::int64_t>(suffix));
  });
}
PYRT_NP std::string float32_text(float v) {                  // as float.__repr__ writes a double
  if (!std::isfinite(v)) return float_repr(v);
  const Digits x = shortest(v);
  if (v != 0 && (x.point > 16 || x.point <= -4)) {
    const NumberText t = scientific(v, 20);
    return t.whole + (t.part.empty() ? "" : "." + t.part) + t.power;
  }
  const NumberText t = positional(v, 60);
  return t.whole + "." + (t.part.empty() ? "0" : t.part);
}
}  // namespace core
PYRT_NP Str ndarray::py_repr() {
  if (scalar) {
    if (kind == Kind::Bool) return at<bool>() ? "np.True_" : "np.False_";
    return std::string("np.") + name_of(kind) + "(" + core::scalar_text(*this) + ")";
  }
  std::string s = "array(" + core::array_text(*this, ", ", 6, 1);
  std::string more;
  if ((count() == 0 && !(shape_ == Dims{0})) || count() > print_options().threshold) more = "shape=" + shape_.text();
  if (count() == 0 || !(kind == Kind::Bool || kind == Kind::I64 || kind == Kind::F64))
    more += (more.empty() ? "dtype=" : ", dtype=") + std::string(name_of(kind));
  if (more.empty()) return s + ")";
  s += ",", more += ")";
  const std::size_t last = s.size() - (s.rfind('\n') + 1);
  const bool wraps = last + more.size() + 1 > static_cast<std::size_t>(print_options().linewidth);
  return s + (wraps ? "\n      " : " ") + more;
}
PYRT_NP Str ndarray::py_format(const Str& spec) {
  if (scalar) {
    if (kind == Kind::F32 && spec.view().empty()) return py_str();
    if (kind == Kind::Bool) return spec.view().empty() ? py_str() : format(py_str(), spec);
    return format(item_at(p), spec);
  }
  if (!spec.view().empty()) {
    if (shape_.n == 0) return format(item_at(p), spec);
    fail<TypeError>("unsupported format string passed to numpy.ndarray.__format__");
  }
  return py_str();
}
PYRT_NP bool ndarray::py_bool() {
  if (kind == Kind::Bool && shape_.n == 0) return at<bool>();
  const std::int64_t n = count();
  if (n > 1) fail("The truth value of an array with more than one element is ambiguous. Use a.any() or a.all()");
  if (n == 0) fail("The truth value of an empty array is ambiguous. Use `array.size > 0` to check that an array is not empty.");
  return truthy(item_at(p));
}
}  // namespace py::numpy
