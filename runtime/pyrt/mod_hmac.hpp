// Python's hmac, on top of hashlib.
#pragma once

#include "mod_hashlib.hpp"

namespace py {
namespace hmac {
namespace detail {
using hashlib::Hash;

// digestmod: the name of a hash, or one of hashlib's functions.
template <class D>
Ref<Hash> hash_of(const D& digestmod) {
  if constexpr (std::convertible_to<const D&, Str>) {
    if (Str(digestmod).is_none()) throw_type_error("Missing required argument 'digestmod'.");
    return hashlib::new_(Str(digestmod));
  } else if constexpr (std::same_as<D, Any>) {
    if (is_none(digestmod)) throw_type_error("Missing required argument 'digestmod'.");
    if (digestmod.template is<Str>()) return hashlib::new_(cast<Str>(digestmod));
    return cast<Ref<Hash>>(digestmod());
  } else {
    // hashlib.sha256 as a value takes the first data.
    if constexpr (requires { digestmod(); }) return cast<Ref<Hash>>(Any(digestmod()));
    else return cast<Ref<Hash>>(Any(digestmod(Any(hashlib::detail::kEmpty))));
  }
}
template <class K>
std::string key_of(const K& key) {
  const Ref<ByteStore> store(py::detail::byte_store(key));
  if (!store) py::detail::wrong_bytes("key: expected bytes or bytearray, but got '{}'", key);
  return store->data;
}
}  // namespace detail

class HMAC final : public Object {
 public:
  HMAC(const Ref<hashlib::Hash>& empty, std::string_view key)
      : name(fmt("hmac-{}", empty->name)), mac_(empty, key), digest_size_(empty->digest_size()), block_size_(empty->block_size()) {}
  HMAC(const HMAC& other) : name(other.name), mac_(other.mac_), digest_size_(other.digest_size_), block_size_(other.block_size_) {}

  Str name;
  Int digest_size() const { return digest_size_; }
  Int block_size() const { return block_size_; }
  template <class B>
  void update(const B& msg) { mac_.inner->update(msg); }
  Bytes digest() const { return mac_.finish(); }
  Str hexdigest() const { return digest().hex(); }
  Ref<HMAC> copy() const { return make<HMAC>(*this); }

  Str py_type_name() override { return "HMAC"; }
  std::string_view py_module() override { return "hmac"; }
  bool py_hasattr(std::string_view attribute) override {
    return attribute == "name" || attribute == "digest_size" || attribute == "block_size" || Object::py_hasattr(attribute);
  }
  Any py_getattr(std::string_view attribute) override {
    if (attribute == "name") return name;
    if (attribute == "digest_size") return digest_size_;
    if (attribute == "block_size") return block_size_;
    return Object::py_getattr(attribute);
  }
  [[gnu::cold]] Any py_call_method(std::string_view method, const Args& args) override {
    if (method == "update") return update(BoundArgs(method, args, {"msg"}, 1)[0]), Any();
    if (method == "copy") return BoundArgs(method, args, {}, 0), copy();
    if (method == "digest") return BoundArgs(method, args, {}, 0), digest();
    if (method == "hexdigest") return BoundArgs(method, args, {}, 0), hexdigest();
    return Object::py_call_method(method, args);
  }

 private:
  hashlib::detail::Mac mac_;
  Int digest_size_, block_size_;
};

template <class K, class M = NoneType, class D = NoneType>
Ref<HMAC> new_(const K& key, const M& msg = {}, const D& digestmod = {}) {
  const std::string secret = detail::key_of(key);
  const Ref<HMAC> mac = make<HMAC>(detail::hash_of(digestmod), secret);
  if (!is_none(msg)) mac->update(msg);
  return mac;
}
template <class K, class M, class D>
Bytes digest(const K& key, const M& msg, const D& digestmod) {
  return new_(key, msg, digestmod)->digest();
}
template <class A, class B>
bool compare_digest(const A& a, const B& b) {
  const Any x(a), y(b);
  if (x.is<Str>() && y.is<Str>()) {
    if (!cast<Str>(x).isascii() || !cast<Str>(y).isascii()) throw_type_error("comparing strings with non-ASCII characters is not supported");
    return cast<Str>(x) == cast<Str>(y);
  }
  const bool left = py::detail::byte_store(x) != nullptr, right = py::detail::byte_store(y) != nullptr;
  if (!left && !right)
    throw_type_error(fmt("unsupported operand types(s) or combination of types: '{}' and '{}'", type_name(x), type_name(y)).view());
  const py::detail::ByteView one(x), two(y);
  return *one == *two;
}

}  // namespace hmac
}  // namespace py
