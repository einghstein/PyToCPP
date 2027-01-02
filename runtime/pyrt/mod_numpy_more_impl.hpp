// numpy: the bodies of the functions declared in mod_numpy_more.hpp (statistics, einsum).
// See PYRT_NUMPY_OBJECT in mod_numpy_core.hpp.
#pragma once

namespace py::numpy {
PYRT_NP Array cov(const Any& m, const Any& y, bool rowvar, bool bias, const Any& ddof) {
  Array x = asarray_of(m)->astype(Kind::F64);
  if (x->shape_.n > 2) fail("m has more than 2 dimensions");
  if (!rowvar && x->shape_.n == 2 && x->shape_[0] != 1) x = x->T();
  x = x->shape_.n == 2 ? x : x->reshaped({1, -1});
  if (!y.is_none()) {
    Array other = asarray_of(y)->astype(Kind::F64);
    if (!rowvar && other->shape_.n == 2 && other->shape_[0] != 1) other = other->T();
    x = concatenate(List<Array>{x, other->shape_.n == 2 ? other : other->reshaped({1, -1})}, Any(0));
  }
  const double by = static_cast<double>(x->shape_[1]) - (ddof.is_none() ? (bias ? 0.0 : 1.0) : float_(ddof));
  const Array off = x - x->mean(Any(1), None, true);
  Array out = matmul(off, off->T()) * (1.0 / std::max(by, 0.0));
  Dims shape;                                               // one variable: a number
  for (int i = 0; i < 2; ++i)
    if (out->shape_[i] != 1) shape.push(out->shape_[i]);
  out = out->reshaped(shape);
  return out;
}
PYRT_NP Array corrcoef(const Any& m, const Any& y, bool rowvar) {
  const Array c = cov(m, y, rowvar);
  if (c->shape_.n == 0) return truediv(c, c);
  const Array size = sqrt(c->diagonal());
  const Array by_row = truediv(c, size->reshaped({-1, 1}));
  return truediv(by_row, size->reshaped({1, -1}))->clip(Any(-1), Any(1));
}
PYRT_NP Array geomspace(double from, double to, const Int& count, bool endpoint) {
  if (from == 0 || to == 0) fail("Geometric sequence cannot include zero");
  if ((from < 0) != (to < 0)) fail("PyToCPP: np.geomspace between numbers of different sign is not supported");
  const double sign = from < 0 ? -1 : 1;
  const Array out = logspace(std::log10(from * sign), std::log10(to * sign), count, endpoint, 10.0) * sign;
  double* p = reinterpret_cast<double*>(out->p);
  const std::int64_t n = out->count();
  if (n > 0) p[0] = from;
  if (n > 1 && endpoint) p[n - 1] = to;
  return out;
}
PYRT_NP Array indices(const Any& dimensions) {
  const Dims shape = dims_of(dimensions);
  std::vector<Array> list;
  for (int i = 0; i < shape.n; ++i) {
    Dims one;
    for (int d = 0; d < shape.n; ++d) one.push(d == i ? shape[d] : 1);
    list.push_back(core::with_axis(broadcast_to(arange(Int(shape[i]))->reshaped(one), shape)->copy(), 0));
  }
  return core::join(list, 0);
}
PYRT_NP VTuple<Array> diag_indices(const Int& n, const Int& ndim) {
  Buffer<Array> out;
  for (std::int64_t i = 0; i < ndim.to_i64(); ++i) out.push_back(arange(n));
  return VTuple<Array>::adopt(std::move(out));
}
PYRT_NP Array frombuffer(const Bytes& data, const Any& type, const Int& count, const Int& offset) {
  const Kind k = core::to_kind(type);
  const std::int64_t size = size_of(k), from = offset.to_i64(), have = static_cast<std::int64_t>(data.size()) - from;
  if (from < 0 || have < 0) fail("offset must be non-negative and no greater than buffer length (" + std::to_string(data.size()) + ")");
  std::int64_t n = count.to_i64();
  if (n < 0) {
    if (have % size) fail("buffer size must be a multiple of element size");
    n = have / size;
  }
  if (n * size > have) fail("buffer is smaller than requested size");
  Array out = ndarray::make(k, {n});
  if (n) std::memcpy(out->p, data.view().data() + from, static_cast<std::size_t>(n * size));
  out->writeable = false;
  return out;
}
PYRT_NP Iter<VTuple<Int>> every_index(Dims shape) {
  if (shape.product() == 0) co_return;
  Dims at;
  for (int i = 0; i < shape.n; ++i) at.push(0);
  while (true) {
    Buffer<Int> item;
    for (int i = 0; i < shape.n; ++i) item.push_back(Int(at[i]));
    co_yield VTuple<Int>::adopt(std::move(item));
    int d = shape.n - 1;
    for (; d >= 0 && ++at[d] == shape[d]; --d) at[d] = 0;
    if (d < 0) co_return;
  }
}
PYRT_NP Iter<Tuple<VTuple<Int>, Array>> ndenumerate_of(Array a) {
  for (VTuple<Int> at : every_index(a->shape_)) {
    char* p = a->p;
    int d = 0;
    for (const Int& i : at) p += i.to_i64() * a->strides[d++];
    co_yield Tuple<VTuple<Int>, Array>{at, a->element(p)};
  }
}
namespace core {
PYRT_NP void put_any(ndarray& out, std::int64_t i, const Any& v) {
  const Array x = array_of(v)->astype(out.kind);
  if (x->shape_.n) fail("setting an array element with a sequence.");
  std::memcpy(out.p + i * size_of(out.kind), x->p, static_cast<std::size_t>(size_of(out.kind)));
}
PYRT_NP Array einsum(const std::string& given, std::vector<Array> list) {
  std::string text;
  for (char c : given)
    if (c != ' ') text += c;
  // '...' stands for the axes without a letter: they get the labels \x01, \x02 ..., counted from the last one.
  std::string rest;
  if (text.find("...") != std::string::npos) {
    const std::size_t end = std::min(text.find("->"), text.size());
    std::string changed;
    std::size_t from = 0;
    for (std::size_t i = 0; from <= end; ++i) {
      const std::size_t to = std::min(text.find(',', from), end);
      std::string part = text.substr(from, to - from);
      if (const std::size_t dots = part.find("..."); dots != std::string::npos && i < list.size()) {
        const int letters = static_cast<int>(part.size()) - 3, n = list[i]->shape_.n - letters;
        if (n < 0) fail("einstein sum subscripts string contains too many subscripts for operand " + std::to_string(i));
        std::string labels;
        for (int k = n; k > 0; --k) labels += static_cast<char>(kMaxDims + 1 - k);
        if (labels.size() > rest.size()) rest = labels;
        part.replace(dots, 3, labels);
      }
      changed += (i ? "," : "") + part;
      from = to + 1;
    }
    if (end < text.size()) {
      std::string out = text.substr(end);
      if (const std::size_t dots = out.find("..."); dots != std::string::npos) out.replace(dots, 3, rest);
      else if (!rest.empty())
        fail("output has more dimensions than subscripts given in einstein sum, but no '...' ellipsis provided to broadcast the extra dimensions.");
      changed += out;
    }
    text = changed;
  }
  const std::size_t arrow = text.find("->");
  std::vector<std::string> in{""};
  for (char c : text.substr(0, arrow)) {
    if (c == ',') in.push_back("");
    else if (std::isalpha(static_cast<unsigned char>(c)) || (c > 0 && c <= kMaxDims)) in.back() += c;
    else if (c == '.') fail("einstein sum subscripts string contains a '.' that is not part of an ellipsis ('...') in operand " + std::to_string(in.size() - 1));
    else fail(std::string("invalid subscript '") + c + "' in einstein sum subscripts string, subscripts must be letters");
  }
  if (in.size() != list.size()) fail(in.size() > list.size() ? "more operands provided to einstein sum function than specified in the subscripts string"
                                                              : "fewer operands provided to einstein sum function than specified in the subscripts string");
  std::string out;
  std::map<char, std::pair<int, std::int64_t>> labels;      // how often, how long
  for (std::size_t i = 0; i < in.size(); ++i) {
    if (static_cast<int>(in[i].size()) != list[i]->shape_.n)
      fail(static_cast<int>(in[i].size()) < list[i]->shape_.n
               ? "operand has more dimensions than subscripts given in einstein sum, but no '...' ellipsis provided to broadcast the extra dimensions."
               : "einstein sum subscripts string contains too many subscripts for operand " + std::to_string(i));
    for (std::size_t d = 0; d < in[i].size(); ++d) {
      auto& [times, size] = labels.try_emplace(in[i][d], 0, 1).first->second;
      const std::int64_t n = list[i]->shape_[static_cast<int>(d)];
      if (size != 1 && n != 1 && n != size) fail("operands could not be broadcast together with remapped shapes [original->remapped]: ");
      ++times;
      size = std::max(size, n);
    }
  }
  if (arrow == std::string::npos) {
    for (const auto& [c, use] : labels)
      if (use.first == 1 || c <= kMaxDims) out += c;
  } else out = text.substr(arrow + 2);
  std::string order = out;
  for (std::size_t i = 0; i < out.size(); ++i) {
    if (!labels.count(out[i])) fail(std::string("einstein sum subscripts string included output subscript '") + out[i] + "' which never appeared in an input");
    if (out.find(out[i], i + 1) != std::string::npos) fail(std::string("einstein sum subscripts string includes output subscript '") + out[i] + "' multiple times");
  }
  for (const auto& [c, use] : labels)
    if (out.find(c) == std::string::npos) order += c;
  Dims shape, result;
  for (char c : order) shape.push(labels[c].second);
  for (char c : out) result.push(labels[c].second);
  Kind k = list[0]->kind;
  for (const Array& a : list) k = common_kind(Operand(ndarray::zeros(k, {1})), Operand(a));
  std::vector<Dims> steps;
  for (std::size_t i = 0; i < list.size(); ++i) {
    list[i] = list[i]->astype(k);
    Dims s;
    for (char c : order) {
      std::int64_t step = 0;
      for (std::size_t d = 0; d < in[i].size(); ++d)
        if (in[i][d] == c && list[i]->shape_[static_cast<int>(d)] != 1) step += list[i]->strides[static_cast<int>(d)];
      s.push(step);
    }
    steps.push_back(s);
  }
  const Array sum = ndarray::zeros(k, result);
  if (shape.product() == 0) return sum->scalar_if_0d();
  visit(k, [&](auto t) {
    using T = decltype(t);
    using W = std::conditional_t<std::is_floating_point_v<T>, T, std::uint64_t>;
    const int last = shape.n - 1, inner = last >= static_cast<int>(out.size()) ? last : -1;   // the innermost sum has a loop of its own
    std::vector<const char*> at;
    for (const Array& a : list) at.push_back(a->p);
    T* to = reinterpret_cast<T*>(sum->p);
    const std::int64_t m = inner >= 0 ? shape[inner] : 1;
    const int outer = inner >= 0 ? inner : shape.n;
    std::int64_t index[kMaxDims] = {}, place = 0;
    while (true) {
      W total = 0;
      for (std::int64_t i = 0; i < m; ++i) {
        W v = 1;
        for (std::size_t x = 0; x < at.size(); ++x) v *= static_cast<W>(*reinterpret_cast<const T*>(at[x] + (inner >= 0 ? i * steps[x][inner] : 0)));
        total += v;
      }
      if constexpr (std::same_as<T, bool>) to[place] = to[place] || total != 0;
      else to[place] = static_cast<T>(static_cast<W>(to[place]) + total);
      int d = outer - 1;
      for (; d >= 0; --d) {
        const std::int64_t step = d < result.n ? sum->strides[d] / static_cast<std::int64_t>(sizeof(T)) : 0;
        for (std::size_t x = 0; x < at.size(); ++x) at[x] += steps[x][d];
        place += step;
        if (++index[d] < shape[d]) break;
        for (std::size_t x = 0; x < at.size(); ++x) at[x] -= steps[x][d] * shape[d];
        place -= step * shape[d];
        index[d] = 0;
      }
      if (d < 0) return;
    }
  });
  return sum->scalar_if_0d();
}
}  // namespace core
}  // namespace py::numpy
