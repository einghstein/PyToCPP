// Python's `queue` module: Queue, LifoQueue, PriorityQueue, SimpleQueue.
// Used through py::Ref<py::queue::Queue<T>>.
#pragma once

#include "sync.hpp"

namespace py::queue {

class Empty : public PYRT_BASE Exception {
 public:
  Str py_type_name() override { return "Empty"; }
  std::string_view py_module() override { return "_queue"; }
};
class Full : public PYRT_BASE Exception {
 public:
  Str py_type_name() override { return "Full"; }
  std::string_view py_module() override { return "queue"; }
};
class ShutDown : public PYRT_BASE Exception {
 public:
  Str py_type_name() override { return "ShutDown"; }
  std::string_view py_module() override { return "queue"; }
};

template <class T>
class Queue : public Object {
 public:
  explicit Queue(const Int& maxsize = 0) : Queue(Order::Fifo, maxsize) {}

  void put(T item, bool block = true, const Any& timeout = None) {
    if (closed_) throw_new<ShutDown>();
    if (full()) {
      if (!block) throw_new<Full>();
      const sync::Deadline deadline = deadline_for(timeout);
      while (full()) {
        if (!not_full_.wait(deadline) && full()) throw_new<Full>();
        if (closed_) throw_new<ShutDown>();
      }
    }
    items_.push_back(std::move(item));
    if (order_ == Order::Priority) sift_down(0, items_.size() - 1);
    ++unfinished_;
    not_empty_.notify_one();
  }

  void put_nowait(T item) { put(std::move(item), false); }

  T get(bool block = true, const Any& timeout = None) {
    if (items_.empty()) {
      if (closed_) throw_new<ShutDown>();
      if (!block) throw_new<Empty>();
      const sync::Deadline deadline = deadline_for(timeout);
      while (items_.empty()) {
        if (!not_empty_.wait(deadline) && items_.empty()) throw_new<Empty>();
        if (closed_ && items_.empty()) throw_new<ShutDown>();
      }
    }
    T item = take();
    not_full_.notify_one();
    return item;
  }
  T get_nowait() { return get(false); }

  Int qsize() const { return Int(items_.size()); }
  bool empty() const { return items_.empty(); }
  bool full() const { return maxsize_ > 0 && qsize() >= maxsize_; }
  Int maxsize() const { return maxsize_; }

  void task_done() {
    if (unfinished_ <= 0) throw_error<ValueError>("task_done() called too many times");
    if (--unfinished_ == 0) all_done_.notify_all();
  }
  void join() {
    while (unfinished_ > 0) all_done_.wait();
  }
  void shutdown(bool immediate = false) {
    closed_ = true;
    if (immediate) {
      unfinished_ -= std::min<std::int64_t>(unfinished_, static_cast<std::int64_t>(items_.size()));
      items_.clear();
      if (unfinished_ == 0) all_done_.notify_all();
    }
    not_empty_.notify_all();
    not_full_.notify_all();
  }

  Str py_type_name() override { return "Queue"; }
  std::string_view py_module() override { return "queue"; }
  Any py_getattr(std::string_view attribute) override {
    if (attribute == "maxsize") return maxsize_;
    return Object::py_getattr(attribute);
  }
  [[gnu::cold]] Any py_call_method(std::string_view method, const Args& args) override {
    if (method == "put") {
      const BoundArgs a("put", args, {"item", "block", "timeout"}, 1);
      return put(a.get<T>(0), a.get<bool>(1, true), a.get<Any>(2, None)), Any();
    }
    if (method == "get") {
      const BoundArgs a("get", args, {"block", "timeout"}, 0);
      return get(a.get<bool>(0, true), a.get<Any>(1, None));
    }
    if (method == "shutdown") return shutdown(BoundArgs("shutdown", args, {"immediate"}, 0).get<bool>(0, false)), Any();
    if (method == "put_nowait") return put_nowait(BoundArgs("put_nowait", args, {"item"}, 1).get<T>(0)), Any();
    BoundArgs(method, args, {}, 0);  // no arguments from here on
    if (method == "get_nowait") return get_nowait();
    if (method == "qsize") return qsize();
    if (method == "empty") return empty();
    if (method == "full") return full();
    if (method == "task_done") return task_done(), Any();
    if (method == "join") return join(), Any();
    return Object::py_call_method(method, args);
  }

 protected:
  enum class Order { Fifo, Lifo, Priority };
  Queue(Order order, const Int& maxsize) : maxsize_(maxsize), order_(order) {}

 private:
  static sync::Deadline deadline_for(const Any& timeout) {
    if (!timeout.is_none() && lt(timeout, 0)) throw_error<ValueError>("'timeout' must be a non-negative number");
    return sync::deadline_after(timeout);
  }

  T take() {
    if (order_ == Order::Fifo) {
      T item = std::move(items_.front());
      items_.pop_front();
      return item;
    }
    T item = std::move(items_.back());
    items_.pop_back();
    if (order_ == Order::Priority && !items_.empty()) {
      std::swap(item, items_.front());
      sift_up();
    }
    return item;
  }

  // The algorithms of heapq, so that equal items come out in CPython's order.
  void sift_down(std::size_t start, std::size_t at) {
    T item = std::move(items_[at]);
    while (at > start) {
      const std::size_t parent = (at - 1) / 2;
      if (!lt(item, items_[parent])) break;
      items_[at] = std::move(items_[parent]);
      at = parent;
    }
    items_[at] = std::move(item);
  }
  void sift_up() {
    std::size_t at = 0;
    T item = std::move(items_[0]);
    for (std::size_t child = 1; child < items_.size(); child = 2 * at + 1) {
      if (child + 1 < items_.size() && !lt(items_[child], items_[child + 1])) ++child;
      items_[at] = std::move(items_[child]);
      at = child;
    }
    items_[at] = std::move(item);
    sift_down(0, at);
  }

  const Int maxsize_;  // 0 or less: unlimited
  const Order order_;
  std::deque<T> items_;
  std::int64_t unfinished_ = 0;
  bool closed_ = false;
  sync::WaitQueue not_empty_, not_full_, all_done_;
};

template <class T>
class LifoQueue : public Queue<T> {
 public:
  explicit LifoQueue(const Int& maxsize = 0) : Queue<T>(Queue<T>::Order::Lifo, maxsize) {}
  Str py_type_name() override { return "LifoQueue"; }
};

template <class T>
class PriorityQueue : public Queue<T> {
 public:
  explicit PriorityQueue(const Int& maxsize = 0) : Queue<T>(Queue<T>::Order::Priority, maxsize) {}
  Str py_type_name() override { return "PriorityQueue"; }
};

template <class T>
class SimpleQueue : public Queue<T> {
 public:
  Str py_type_name() override { return "SimpleQueue"; }
  std::string_view py_module() override { return "_queue"; }
};

}  // namespace py::queue
