// PyToCPP runtime: the one header generated programs include.
//
//   declarations   object int str any exceptions ops func format io
//   containers     iter range list tuple dict set bytes
//   bodies         *_impl.hpp, which need all of the above
//   builtins       sorted, min, enumerate...
//
// Headers for Python modules (mod_math.hpp...) are included on demand.
#pragma once

#include "config.hpp"
#include "gil.hpp"
#include "object.hpp"
#include "int.hpp"
#include "str.hpp"
#include "any.hpp"
#include "exceptions.hpp"
#include "ops.hpp"
#include "func.hpp"
#include "format.hpp"
#include "io.hpp"
#include "main.hpp"

// Containers.  (__has_include: they are developed separately.)
#if __has_include("iter.hpp")
#include "iter.hpp"
#endif
#if __has_include("range.hpp")
#include "range.hpp"
#endif
#if __has_include("list.hpp")
#include "list.hpp"
#endif
#if __has_include("tuple.hpp")
#include "tuple.hpp"
#endif
#if __has_include("dict.hpp")
#include "dict.hpp"
#endif
#if __has_include("set.hpp")
#include "set.hpp"
#endif
#include "bytes.hpp"

#if __has_include("exceptions_impl.hpp")
#include "exceptions_impl.hpp"
#endif
#if __has_include("int_impl.hpp")
#include "int_impl.hpp"
#endif
#if defined(PYRT_BIGINT)
#include "bigint_impl.hpp"
#endif
#if __has_include("str_impl.hpp")
#include "str_impl.hpp"
#endif
#if __has_include("any_impl.hpp")
#include "any_impl.hpp"
#endif
#if __has_include("object_impl.hpp")
#include "object_impl.hpp"
#endif
#if __has_include("ops_impl.hpp")
#include "ops_impl.hpp"
#endif
#if __has_include("func_impl.hpp")
#include "func_impl.hpp"
#endif
#if __has_include("format_impl.hpp")
#include "format_impl.hpp"
#endif
#if __has_include("io_impl.hpp")
#include "io_impl.hpp"
#endif
#if __has_include("iter_impl.hpp")
#include "iter_impl.hpp"
#endif
#if __has_include("range_impl.hpp")
#include "range_impl.hpp"
#endif
#if __has_include("list_impl.hpp")
#include "list_impl.hpp"
#endif
#if __has_include("tuple_impl.hpp")
#include "tuple_impl.hpp"
#endif
#if __has_include("dict_impl.hpp")
#include "dict_impl.hpp"
#endif
#if __has_include("set_impl.hpp")
#include "set_impl.hpp"
#endif
#if __has_include("builtins.hpp")
#include "builtins.hpp"
#endif
#if __has_include("builtins_impl.hpp")
#include "builtins_impl.hpp"
#endif
#include "bytes_impl.hpp"
#include "enum.hpp"
#include "file.hpp"
#if __has_include("main_impl.hpp")
#include "main_impl.hpp"
#endif
