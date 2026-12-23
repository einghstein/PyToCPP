// Python's heapq: a binary min-heap inside a List<T>.
//
// The sift algorithms are CPython's, so the list has the same layout after
// every operation.
#pragma once

#include "pyrt.hpp"

namespace py::heapq {

namespace detail {
// Holds an item taken out of the heap and puts it back into the current hole,
// also when a comparison raises.
template <class T>
struct Hole {
  Buffer<T>& heap;
  std::size_t position;
  T item;
  Hole(Buffer<T>& heap, std::size_t position) : heap(heap), position(position), item(std::move(heap[position])) {}
  Hole(const Hole&) = delete;
  Hole& operator=(const Hole&) = delete;
  ~Hole() { heap[position] = std::move(item); }
  void move_to(std::size_t i) {
    heap[position] = std::move(heap[i]);
    position = i;
  }
};

// Moves an item up to its place, but not above `top`.
template <class T>
void rise(Hole<T>& hole, std::size_t top) {
  while (hole.position > top) {
    const std::size_t parent = (hole.position - 1) >> 1;
    if (!lt(hole.item, hole.heap[parent])) break;
    hole.move_to(parent);
  }
}
// Moves the smaller child up until a leaf is free, then lets the item rise.
template <class T>
void sink(Buffer<T>& heap, std::size_t start) {
  Hole<T> hole(heap, start);
  const std::size_t end = heap.size(), first_leaf = end >> 1;
  while (hole.position < first_leaf) {
    std::size_t child = 2 * hole.position + 1;
    if (child + 1 < end && !lt(heap[child], heap[child + 1])) ++child;
    hole.move_to(child);
  }
  rise(hole, start);
}

template <class T>
Buffer<T>& items_of(const List<T>& heap) {
  if (!heap.get()) [[unlikely]] throw_type_error("heap argument must be a list, not NoneType");
  return heap.get()->items;
}
}  // namespace detail

template <class T>
void heappush(const List<T>& heap, std::type_identity_t<T> item) {
  Buffer<T>& items = detail::items_of(heap);
  items.push_back(std::move(item));
  detail::Hole<T> hole(items, items.size() - 1);
  detail::rise(hole, 0);
}

template <class T>
T heappop(const List<T>& heap) {
  Buffer<T>& items = detail::items_of(heap);
  if (items.empty()) [[unlikely]] throw_index_error("index out of range");
  T last = items.take(items.size() - 1);
  if (items.empty()) return last;
  std::swap(items[0], last);
  detail::sink(items, 0);
  return last;
}

template <class T>
void heapify(const List<T>& heap) {
  Buffer<T>& items = detail::items_of(heap);
  for (std::size_t i = items.size() / 2; i-- > 0;) detail::sink(items, i);
}

template <class T>
T heapreplace(const List<T>& heap, std::type_identity_t<T> item) {
  Buffer<T>& items = detail::items_of(heap);
  if (items.empty()) [[unlikely]] throw_index_error("index out of range");
  std::swap(items[0], item);
  detail::sink(items, 0);
  return item;
}

template <class T>
T heappushpop(const List<T>& heap, std::type_identity_t<T> item) {
  Buffer<T>& items = detail::items_of(heap);
  if (items.empty() || !lt(items[0], item)) return item;
  std::swap(items[0], item);
  detail::sink(items, 0);
  return item;
}

namespace detail {
template <class X, class F>
auto best(const Int& n, X&& iterable, F key, bool largest) {
  auto items = List<elem_t<X>>::make(std::forward<X>(iterable));
  items.sort(std::move(key), largest);
  return items.slice(0, n < Int(0) ? Int(0) : n);
}
}  // namespace detail

template <class X, class F = NoneType>
auto nlargest(const Int& n, X&& iterable, F key = {}) {
  return detail::best(n, std::forward<X>(iterable), std::move(key), true);
}
template <class X, class F = NoneType>
auto nsmallest(const Int& n, X&& iterable, F key = {}) {
  return detail::best(n, std::forward<X>(iterable), std::move(key), false);
}

// Merges sorted iterables; equal items come in the order of the iterables.
template <class T, class F>
class Merge : public LazyView<Merge<T, F>, T> {
  static auto key_of(F& key, const T& item) {
    if constexpr (std::same_as<F, NoneType>) {
      return item;
    } else {
      return call_function(key, item);
    }
  }
  using K = value_t<decltype(key_of(std::declval<F&>(), std::declval<const T&>()))>;
  struct Entry {
    K key;
    T item;
    std::size_t source;
  };

 public:
  Merge(F key, bool reverse, std::vector<Iter<T>> sources)
      : key_(std::move(key)), reverse_(reverse), sources_(std::move(sources)) {}

  bool step(T& out) {
    // The source of the last item is advanced only now, as in CPython.
    if (!started_) {
      started_ = true;
      for (std::size_t i = 0; i < sources_.size(); ++i) pull(i);
    } else if (!heads_.empty()) {
      const std::size_t source = heads_.back().source;
      heads_.pop_back();
      pull(source);
    }
    if (heads_.empty()) return false;
    std::pop_heap(heads_.begin(), heads_.end(), later());
    out = heads_.back().item;
    return true;
  }

 private:
  auto later() const {
    return [this](const Entry& a, const Entry& b) {
      if (reverse_ ? lt(a.key, b.key) : lt(b.key, a.key)) return true;
      if (reverse_ ? lt(b.key, a.key) : lt(a.key, b.key)) return false;
      return a.source > b.source;
    };
  }
  void pull(std::size_t source) {
    T item{};
    if (!sources_[source].step(item)) return;
    K key = key_of(key_, item);
    heads_.push_back({std::move(key), std::move(item), source});
    std::push_heap(heads_.begin(), heads_.end(), later());
  }

  F key_;
  bool reverse_;
  std::vector<Iter<T>> sources_;
  std::vector<Entry> heads_;  // a heap, except that the last item given out stays at the back
  bool started_ = false;
};
template <class T, class F, class... Xs>
auto merge(F key, bool reverse, Xs&&... iterables) {
  return Merge<T, F>(std::move(key), reverse, {Iter<T>(std::forward<Xs>(iterables))...});
}
template <class T, class F, class X>
auto merge_star(F key, bool reverse, const X& iterables) {
  std::vector<Iter<T>> sources;
  for (const auto& source : List<elem_t<X>>::make(iterables)) sources.emplace_back(source);
  return Merge<T, F>(std::move(key), reverse, std::move(sources));
}

}  // namespace py::heapq
