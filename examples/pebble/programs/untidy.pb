# This one is not neat: `fmt` writes it again, `check` finds its mistakes.
let   xs=[1,2,  3]   # three numbers


fn  twice( f,x ){return f(f(x))}
fn unused(a) { return a
    print("never") }
if len(xs)>2{ print( twice(fn(x)=>x*2+1 , 5),-(1+2)**2,(1+2)*3-4-(5-6) ) }
elif true { }
else{
  # nothing here
}
let table = {"first": [1, 2, 3, 4, 5, 6, 7, 8, 9], "second": [10, 11, 12, 13, 14, 15, 16], "third": "a text \{with\} {xs[0]+1}"}
for i,v in [[1,2],[3,4]]{ let w=i*v ;xs.push( i<v?"less":"more" )
  while not(i>v) and false{ break } }
print(xs|>len,2**3**2,(2**3)**2,-2**2 , not true or true)
# the end
