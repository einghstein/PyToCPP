"""Groups, layers and collisions of pygame.sprite."""
import pygame
from pygame import sprite as S, Rect, Surface


class P(S.Sprite):
    def __init__(self, x, y, w, h, *g):
        super().__init__(*g)
        self.image = Surface((w, h))
        self.rect = Rect(x, y, w, h)
        self.n = 0

    def update(self, *a, **k):
        self.n += 1


class Q(S.Sprite):
    pass


def attempt(name, test):
    try:
        print(name, "->", test())
    except Exception as x:
        print(name, "->", type(x).__name__, x)


pygame.init()
a = P(0, 0, 10, 10)
b = P(5, 5, 10, 10)
c = P(50, 50, 4, 4)
g = S.Group(a, b)
h = S.Group([b, c])
e = S.Group()
one = S.GroupSingle(a)
u = S.LayeredUpdates()

attempt("a", lambda: a)
attempt("g", lambda: g)
attempt("one", lambda: one)
attempt("u", lambda: u)
attempt("a.alive()", lambda: a.alive())
attempt("b.groups()==[g,h]", lambda: b.groups()==[g,h])
attempt("a.add(h)", lambda: a.add(h))
attempt("a in h", lambda: a in h)
attempt("h.has(a)", lambda: h.has(a))
attempt("h.has(a,b)", lambda: h.has(a,b))
attempt("h.has([a,c])", lambda: h.has([a,c]))
attempt("h.has(S.Sprite())", lambda: h.has(S.Sprite()))
attempt("a.remove(h)", lambda: a.remove(h))
attempt("a in h", lambda: a in h)
attempt("len(g)", lambda: len(g))
attempt("bool(g)", lambda: bool(g))
attempt("bool(e)", lambda: bool(e))
attempt("g.sprites()==[a,b]", lambda: g.sprites()==[a,b])
attempt("list(g)==[a,b]", lambda: list(g)==[a,b])
attempt("g.add(b)", lambda: g.add(b))
attempt("len(g)", lambda: len(g))
attempt("g.add([a,[b,c]],h)", lambda: g.add([a,[b,c]],h))
attempt("len(g)", lambda: len(g))
attempt("g.remove(c)", lambda: g.remove(c))
attempt("len(g)", lambda: len(g))
attempt("g.remove(c,b)", lambda: g.remove(c,b))
attempt("g.remove(5)", lambda: g.remove(5))
attempt("g.copy()", lambda: g.copy())
attempt("len(g.copy())", lambda: len(g.copy()))
attempt("g.update(1,k=2)", lambda: g.update(1,k=2))
attempt("a.n", lambda: a.n)
attempt("a.kill()", lambda: a.kill())
attempt("a.alive()", lambda: a.alive())
attempt("g.sprites()", lambda: g.sprites())
attempt("len(one)", lambda: len(one))
attempt("g.empty()", lambda: g.empty())
attempt("len(g)", lambda: len(g))
attempt("one.sprite", lambda: one.sprite)
attempt("one.add(a)", lambda: one.add(a))
attempt("one.sprite is a", lambda: one.sprite is a)
attempt("one.add(b)", lambda: one.add(b))
attempt("one.sprite is b", lambda: one.sprite is b)
attempt("one.sprites()==[b]", lambda: one.sprites()==[b])
attempt("b in one", lambda: b in one)
attempt("bool(one)", lambda: bool(one))
attempt("one.empty()", lambda: one.empty())
attempt("one.sprite", lambda: one.sprite)
attempt("bool(one)", lambda: bool(one))
attempt("one.add(a,b)", lambda: one.add(a,b))
attempt("one.sprite is b", lambda: one.sprite is b)
attempt("b.kill()", lambda: b.kill())
attempt("one.sprite", lambda: one.sprite)
attempt("a in one", lambda: a in one)
attempt("g.add(a,b,c)", lambda: g.add(a,b,c))
attempt("S.collide_rect(a,b)", lambda: S.collide_rect(a,b))
attempt("S.collide_rect(a,c)", lambda: S.collide_rect(a,c))
attempt("S.collide_rect_ratio(.5)(a,b)", lambda: S.collide_rect_ratio(.5)(a,b))
attempt("S.collide_rect_ratio(5)(a,c)", lambda: S.collide_rect_ratio(5)(a,c))
attempt("S.collide_circle(a,b)", lambda: S.collide_circle(a,b))
attempt("S.collide_circle(a,c)", lambda: S.collide_circle(a,c))
attempt("S.collide_circle_ratio(.3)(a,b)", lambda: S.collide_circle_ratio(.3)(a,b))
attempt("S.collide_circle_ratio(9)(a,c)", lambda: S.collide_circle_ratio(9)(a,c))
attempt("S.collide_mask(a,b)", lambda: S.collide_mask(a,b))
attempt("S.collide_mask(a,c)", lambda: S.collide_mask(a,c))
attempt("S.spritecollide(a,g,False)==[a,b]", lambda: S.spritecollide(a,g,False)==[a,b])
attempt("S.spritecollide(a,g,False,S.collide_circle)==[a,b]", lambda: S.spritecollide(a,g,False,S.collide_circle)==[a,b])
attempt("S.spritecollide(a,g,False,collided=lambda p,q: True)==[a,b,c]", lambda: S.spritecollide(a,g,False,collided=lambda p,q: True)==[a,b,c])
attempt("S.spritecollideany(a,g) is a", lambda: S.spritecollideany(a,g) is a)
attempt("S.spritecollideany(c,S.Group(a))", lambda: S.spritecollideany(c,S.Group(a)))
attempt("S.groupcollide(S.Group(a),g,False,False)=={a:[a,b]}", lambda: S.groupcollide(S.Group(a),g,False,False)=={a:[a,b]})
attempt("S.groupcollide(S.Group(a),g,False,True)", lambda: S.groupcollide(S.Group(a),g,False,True))
attempt("len(g)", lambda: len(g))
attempt("S.spritecollide(a,S.Group(a),True)", lambda: S.spritecollide(a,S.Group(a),True))
attempt("a.alive()", lambda: a.alive())
attempt("u.add(a)", lambda: u.add(a))
attempt("u.add(b,layer=5)", lambda: u.add(b,layer=5))
attempt("u.add(c,layer=-1)", lambda: u.add(c,layer=-1))
attempt("u.sprites()==[c,a,b]", lambda: u.sprites()==[c,a,b])
attempt("u.layers()", lambda: u.layers())
attempt("u.get_layer_of_sprite(b)", lambda: u.get_layer_of_sprite(b))
attempt("u.get_top_layer()", lambda: u.get_top_layer())
attempt("u.get_bottom_layer()", lambda: u.get_bottom_layer())
attempt("u.get_top_sprite() is b", lambda: u.get_top_sprite() is b)
attempt("u.get_sprite(0) is c", lambda: u.get_sprite(0) is c)
attempt("u.get_sprites_at((7,7))==[a,b]", lambda: u.get_sprites_at((7,7))==[a,b])
attempt("u.move_to_front(c)", lambda: u.move_to_front(c))
attempt("u.sprites()==[a,b,c]", lambda: u.sprites()==[a,b,c])
attempt("u.layers()", lambda: u.layers())
attempt("u.move_to_back(b)", lambda: u.move_to_back(b))
attempt("u.layers()", lambda: u.layers())
attempt("u.change_layer(a,9)", lambda: u.change_layer(a,9))
attempt("u.layers()", lambda: u.layers())
attempt("u.remove_sprites_of_layer(9)==[a]", lambda: u.remove_sprites_of_layer(9)==[a])
attempt("u.sprites()==[b,c]", lambda: u.sprites()==[b,c])
attempt("u.switch_layer(4,5)", lambda: u.switch_layer(4,5))
attempt("u.layers()", lambda: u.layers())
attempt("u.get_sprites_from_layer(5)==[c]", lambda: u.get_sprites_from_layer(5)==[c])
attempt("u", lambda: u)
attempt("S.Sprite(g).alive()", lambda: S.Sprite(g).alive())
attempt("a.layer", lambda: a.layer)
attempt("S.collide_mask(S.Sprite(),a)", lambda: S.collide_mask(S.Sprite(),a))
attempt("S.DirtySprite()", lambda: S.DirtySprite())
attempt("S.DirtySprite().dirty", lambda: S.DirtySprite().dirty)
attempt("S.DirtySprite().visible", lambda: S.DirtySprite().visible)
attempt("S.DirtySprite().layer", lambda: S.DirtySprite().layer)
attempt("S.DirtySprite().blendmode", lambda: S.DirtySprite().blendmode)
scr = pygame.display.set_mode((64, 64))
a.image.fill("red")
b.image.fill("blue")
g = S.Group(a, b)
print(g.draw(scr))
print(scr.get_at((0, 0)), scr.get_at((14, 14)), g.lostsprites)
bg = Surface((64, 64))
bg.fill("green")
b.rect.x = 30
g.clear(scr, bg)
print(scr.get_at((0, 0)), scr.get_at((14, 14)))
print(g.draw(scr))
r = S.RenderUpdates(a, b)
print(r.draw(scr))
a.rect.x = 3
print(r.draw(scr))
b.rect.move_ip(20, 20)
print(r.draw(scr))
a.kill()
print(r.draw(scr))
print(r.draw(scr))
m = S.LayeredUpdates(a, b, default_layer=3)
print(m.layers(), m.draw(scr))
a._layer = 7
m2 = S.LayeredUpdates(a, b)
print(m2.layers())
a.rect.x = 0
print(m.draw(scr), m.get_sprites_from_layer(3) == [a, b])


def wipe(sc, rc):
    print("cb", rc, sc.get_size())


g.clear(scr, wipe)
q = Q()
q.image = Surface((2, 2))
q.rect = (1, 2)
print(S.Group(q).draw(scr), S.RenderUpdates(q).draw(scr))


class Hero(S.DirtySprite):
    def __init__(self, group):
        self._layer = 4
        S.DirtySprite.__init__(self, group)
        self.image = Surface((3, 3), pygame.SRCALPHA)
        pygame.draw.circle(self.image, (255, 0, 0), (1, 1), 1)
        self.rect = self.image.get_rect(center=(20, 20))
        self.radius = 2
        self.mask = pygame.mask.from_surface(self.image)


hero = Hero(u)
print(hero, hero.layer, u.layers(), u.get_layer_of_sprite(hero), hero.dirty, hero.visible)
hero.dirty = 0
hero.visible = 0
print(hero.dirty, hero.visible)
other = Hero(u)
other.rect.x += 2
print(S.collide_mask(hero, other), S.collide_circle(hero, other), S.spritecollide(hero, u, False, S.collide_mask) == [hero, other])
print(S.spritecollide(hero, u, False, S.collide_circle_ratio(0.1)) == [hero], len(u))
one = S.GroupSingle()
one.sprite = hero
print(one.sprite is hero, one)
for s in u:
    print(s, s.rect, s in u, s in one)
