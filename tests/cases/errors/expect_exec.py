# expect-error: exec
source = "x = 5"
namespace = {}
exec(source, namespace)
print(namespace["x"])
