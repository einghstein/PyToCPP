"""pygame.sprite for translated programs: sprites, groups and collisions.

It has the names and the behaviour of pygame's module and is translated together with the
program.  `LayeredDirty` is not here.
"""

from typing import Any

import pygame
from pygame.mask import from_surface
from pygame.rect import Rect, _touching


class Sprite:
    """Something in the game.  Subclasses set `image` and `rect`."""

    _layer: Any = None  # may be set before Sprite.__init__ runs

    def __init__(self, *groups: Any) -> None:
        self.__groups: dict[AbstractGroup, int] = {}
        if groups:
            self.add(*groups)

    def add(self, *groups: Any) -> None:
        for group in groups:
            if isinstance(group, AbstractGroup):
                if group not in self.__groups:
                    group.add_internal(self)
                    self.add_internal(group)
            else:
                self.add(*group)

    def remove(self, *groups: Any) -> None:
        for group in groups:
            if isinstance(group, AbstractGroup):
                if group in self.__groups:
                    group.remove_internal(self)
                    self.remove_internal(group)
            else:
                self.remove(*group)

    def add_internal(self, group: "AbstractGroup") -> None:
        self.__groups[group] = 0

    def remove_internal(self, group: "AbstractGroup") -> None:
        del self.__groups[group]

    def update(self, *args: Any, **kwargs: Any) -> None:
        pass

    def kill(self) -> None:
        for group in list(self.__groups):
            group.remove_internal(self)
        self.__groups.clear()

    def groups(self) -> "list[AbstractGroup]":
        return list(self.__groups)

    def alive(self) -> bool:
        return len(self.__groups) > 0

    @property
    def layer(self) -> Any:
        if self._layer is None:
            raise AttributeError(f"'{type(self).__name__}' object has no attribute '_layer'")
        return self._layer

    @layer.setter
    def layer(self, value: Any) -> None:
        if self.alive():
            raise AttributeError("Can't set layer directly after adding to group. Use group.change_layer(sprite, new_layer) instead.")
        self._layer = value

    def __repr__(self) -> str:
        return f"<{type(self).__name__} Sprite(in {len(self.__groups)} groups)>"


class DirtySprite(Sprite):
    def __init__(self, *groups: Any) -> None:
        self.dirty = 1
        self.blendmode = 0
        self._visible = 1
        if self._layer is None:
            self._layer = 0
        self.source_rect: Any = None
        super().__init__(*groups)

    @property
    def visible(self) -> int:
        return self._visible

    @visible.setter
    def visible(self, value: int) -> None:
        self._visible = value
        if self.dirty < 2:
            self.dirty = 1

    def __repr__(self) -> str:
        return f"<{type(self).__name__} DirtySprite(in {len(self.groups())} groups)>"


class AbstractGroup:
    """What all groups have in common."""

    def __init__(self) -> None:
        self.spritedict: dict[Sprite, Any] = {}  # where each sprite was drawn last
        self.lostsprites: list[Any] = []  # where removed sprites were drawn

    def sprites(self) -> list[Sprite]:
        return list(self.spritedict)

    def add_internal(self, sprite: Sprite, layer: Any = None) -> None:
        self.spritedict[sprite] = None

    def remove_internal(self, sprite: Sprite) -> None:
        drawn = self.spritedict.pop(sprite)
        if drawn is not None:
            self.lostsprites.append(drawn)

    def has_internal(self, sprite: Sprite) -> bool:
        return sprite in self.spritedict

    def __iter__(self) -> Any:
        return iter(self.sprites())

    def __contains__(self, sprite: Any) -> bool:
        return self.has(sprite)

    def _add_all(self, sprites: Any, layer: Any) -> None:
        for sprite in sprites:
            if isinstance(sprite, Sprite):
                if not self.has_internal(sprite):
                    self.add_internal(sprite, layer)
                    sprite.add_internal(self)
            elif isinstance(sprite, AbstractGroup):
                self._add_all(sprite.sprites(), layer)
            elif hasattr(sprite, "__iter__"):
                self._add_all(sprite, layer)
            else:
                raise AttributeError(f"'{type(sprite).__name__}' object has no attribute 'add_internal'")

    def add(self, *sprites: Any) -> None:
        self._add_all(sprites, None)

    def remove(self, *sprites: Any) -> None:
        for sprite in sprites:
            if isinstance(sprite, Sprite):
                if self.has_internal(sprite):
                    self.remove_internal(sprite)
                    sprite.remove_internal(self)
            elif isinstance(sprite, AbstractGroup):
                self.remove(*sprite.sprites())
            elif hasattr(sprite, "__iter__"):
                self.remove(*sprite)

    def has(self, *sprites: Any) -> bool:
        if not sprites:
            return False
        for sprite in sprites:
            if isinstance(sprite, Sprite):
                if not self.has_internal(sprite):
                    return False
            elif isinstance(sprite, AbstractGroup):
                if not self.has(*sprite.sprites()):
                    return False
            elif not self.has(*sprite):
                return False
        return True

    def update(self, *args: Any, **kwargs: Any) -> None:
        for sprite in self.sprites():
            sprite.update(*args, **kwargs)

    def draw(self, surface: pygame.Surface, bgsurf: Any = None, special_flags: int = 0) -> list[Any]:
        for sprite in self.sprites():
            self.spritedict[sprite] = surface.blit(sprite.image, sprite.rect, None, special_flags)
        self.lostsprites = []
        return self.lostsprites

    def clear(self, surface: pygame.Surface, bgd: Any) -> None:
        old = self.lostsprites + [rect for rect in self.spritedict.values() if rect is not None]
        if callable(bgd):
            for rect in old:
                bgd(surface, rect)
        else:
            for rect in old:
                surface.blit(bgd, rect, rect)

    def empty(self) -> None:
        for sprite in self.sprites():
            self.remove_internal(sprite)
            sprite.remove_internal(self)

    def __bool__(self) -> bool:
        return len(self.sprites()) > 0

    def __len__(self) -> int:
        return len(self.sprites())

    def __repr__(self) -> str:
        return f"<{type(self).__name__}({len(self)} sprites)>"

    def _draw_changed(self, surface: pygame.Surface, special_flags: int) -> list[Any]:
        """Draws the sprites and tells which parts of the surface are different now."""
        dirty = self.lostsprites
        self.lostsprites = []
        for sprite in self.sprites():
            old = self.spritedict[sprite]
            new = surface.blit(sprite.image, sprite.rect, None, special_flags)
            if old is None:
                dirty.append(new)
            elif new.colliderect(old):
                dirty.append(new.union(old))
            else:
                dirty.append(new)
                dirty.append(old)
            self.spritedict[sprite] = new
        return dirty


class Group(AbstractGroup):
    def __init__(self, *sprites: Any) -> None:
        super().__init__()
        self.add(*sprites)

    def copy(self) -> "Group":
        if type(self) is not Group:
            raise TypeError(f"copy() of the group class '{type(self).__name__}' is not supported by PyToCPP")
        return Group(self.sprites())


RenderPlain = Group
RenderClear = Group


class RenderUpdates(Group):
    def copy(self) -> "RenderUpdates":
        if type(self) is not RenderUpdates:
            raise TypeError(f"copy() of the group class '{type(self).__name__}' is not supported by PyToCPP")
        return RenderUpdates(self.sprites())

    def draw(self, surface: pygame.Surface, bgsurf: Any = None, special_flags: int = 0) -> list[Any]:
        return self._draw_changed(surface, special_flags)


class OrderedUpdates(RenderUpdates):
    """The sprites are drawn in the order they came: here every group does that."""

    def copy(self) -> "OrderedUpdates":
        if type(self) is not OrderedUpdates:
            raise TypeError(f"copy() of the group class '{type(self).__name__}' is not supported by PyToCPP")
        return OrderedUpdates(self.sprites())


class LayeredUpdates(AbstractGroup):
    """Sprites in layers; those in higher layers are drawn later."""

    def __init__(self, *sprites: Any, **kwargs: Any) -> None:
        super().__init__()
        self._order: list[Sprite] = []
        self._layers: dict[Sprite, int] = {}
        self._default_layer: int = kwargs.get("default_layer", 0)
        self.add(*sprites, **kwargs)

    def copy(self) -> "LayeredUpdates":
        if type(self) is not LayeredUpdates:
            raise TypeError(f"copy() of the group class '{type(self).__name__}' is not supported by PyToCPP")
        return LayeredUpdates(self.sprites())

    def _put(self, sprite: Sprite, layer: int) -> None:
        low, high = 0, len(self._order)
        while low < high:
            middle = (low + high) // 2
            if self._layers[self._order[middle]] <= layer:
                low = middle + 1
            else:
                high = middle
        self._order.insert(low, sprite)
        self._layers[sprite] = layer

    def add_internal(self, sprite: Sprite, layer: Any = None) -> None:
        self.spritedict[sprite] = None
        if layer is None:
            if sprite._layer is None:
                sprite._layer = self._default_layer
            layer = sprite._layer
        elif sprite._layer is not None:
            sprite._layer = layer
        self._put(sprite, layer)

    def add(self, *sprites: Any, **kwargs: Any) -> None:
        self._add_all(sprites, kwargs.get("layer"))

    def remove_internal(self, sprite: Sprite) -> None:
        super().remove_internal(sprite)
        self._order.remove(sprite)
        del self._layers[sprite]

    def sprites(self) -> list[Sprite]:
        return self._order.copy()

    def draw(self, surface: pygame.Surface, bgsurf: Any = None, special_flags: int = 0) -> list[Any]:
        return self._draw_changed(surface, special_flags)

    def get_sprites_at(self, pos: Any) -> list[Sprite]:
        spot = Rect(pos, (1, 1))
        return [sprite for sprite in self._order if spot.colliderect(sprite.rect)]

    def get_sprite(self, idx: int) -> Sprite:
        return self._order[idx]

    def remove_sprites_of_layer(self, layer_nr: int) -> list[Sprite]:
        removed = self.get_sprites_from_layer(layer_nr)
        self.remove(*removed)
        return removed

    def layers(self) -> list[int]:
        return sorted(set(self._layers.values()))

    def change_layer(self, sprite: Sprite, new_layer: int) -> None:
        self._order.remove(sprite)
        del self._layers[sprite]
        self._put(sprite, new_layer)
        if sprite._layer is not None:
            sprite._layer = new_layer

    def get_layer_of_sprite(self, sprite: Sprite) -> int:
        return self._layers.get(sprite, self._default_layer)

    def get_top_layer(self) -> int:
        return self._layers[self._order[-1]]

    def get_bottom_layer(self) -> int:
        return self._layers[self._order[0]]

    def move_to_front(self, sprite: Sprite) -> None:
        self.change_layer(sprite, self.get_top_layer())

    def move_to_back(self, sprite: Sprite) -> None:
        self.change_layer(sprite, self.get_bottom_layer() - 1)

    def get_top_sprite(self) -> Sprite:
        return self._order[-1]

    def get_sprites_from_layer(self, layer: int) -> list[Sprite]:
        return [sprite for sprite in self._order if self._layers[sprite] == layer]

    def switch_layer(self, layer1_nr: int, layer2_nr: int) -> None:
        first = self.remove_sprites_of_layer(layer1_nr)
        for sprite in self.get_sprites_from_layer(layer2_nr):
            self.change_layer(sprite, layer1_nr)
        self.add(*first, layer=layer2_nr)


class GroupSingle(AbstractGroup):
    """Holds one sprite: a new one takes the place of the old one."""

    def __init__(self, sprite: Any = None) -> None:
        super().__init__()
        if sprite is not None:
            self.add(sprite)

    def copy(self) -> "GroupSingle":
        return GroupSingle(self.sprite)

    def add_internal(self, sprite: Sprite, layer: Any = None) -> None:
        for old in self.sprites():
            old.remove_internal(self)
            self.remove_internal(old)
        self.spritedict[sprite] = None

    @property
    def sprite(self) -> Any:
        for sprite in self.spritedict:
            return sprite
        return None

    @sprite.setter
    def sprite(self, value: Any) -> None:
        self.add(value)


# ---- Collisions ------------------------------------------------------------------------


def collide_rect(left: Any, right: Any) -> bool:
    return _touching(left.rect, right.rect)


class collide_rect_ratio:
    """collide_rect with rectangles made larger or smaller first."""

    def __init__(self, ratio: float) -> None:
        self.ratio = ratio

    def _scaled(self, sprite: Any) -> Rect:
        rect = sprite.rect
        return rect.inflate(rect.width * self.ratio - rect.width, rect.height * self.ratio - rect.height)

    def __call__(self, left: Any, right: Any) -> bool:
        return bool(self._scaled(left).colliderect(self._scaled(right)))


def _radius(sprite: Any) -> float:
    """The attribute `radius`, or half the diagonal of the rectangle."""
    if hasattr(sprite, "radius"):
        return float(sprite.radius)
    width, height = sprite.rect.size
    return 0.5 * float(width * width + height * height) ** 0.5


def _circles_touch(left: Any, right: Any, ratio: float) -> bool:
    x = left.rect.centerx - right.rect.centerx
    y = left.rect.centery - right.rect.centery
    reach = _radius(left) * ratio + _radius(right) * ratio
    return bool(x * x + y * y <= reach * reach)


def collide_circle(left: Any, right: Any) -> bool:
    return _circles_touch(left, right, 1.0)


class collide_circle_ratio:
    def __init__(self, ratio: float) -> None:
        self.ratio = ratio

    def __call__(self, left: Any, right: Any) -> bool:
        return _circles_touch(left, right, self.ratio)


def _mask_of(sprite: Any) -> Any:
    return sprite.mask if hasattr(sprite, "mask") else from_surface(sprite.image)


def collide_mask(left: Any, right: Any) -> Any:
    """The first solid pixel of `left` that touches one of `right`, or None."""
    a, b = left.rect, right.rect
    return _mask_of(left).overlap(_mask_of(right), (b[0] - a[0], b[1] - a[1]))


def spritecollide(sprite: Any, group: Any, dokill: Any, collided: Any = None) -> list[Any]:
    """The sprites of `group` that touch `sprite`."""
    found = []
    for other in group.sprites():
        if collided(sprite, other) if collided is not None else _touching(sprite.rect, other.rect):
            found.append(other)
            if dokill:
                other.kill()
    return found


def groupcollide(groupa: Any, groupb: Any, dokilla: Any, dokillb: Any, collided: Any = None) -> dict[Any, list[Any]]:
    """{sprite of groupa: [the sprites of groupb it touches]}"""
    crashed: dict[Any, list[Any]] = {}
    for sprite in groupa.sprites():
        touched = spritecollide(sprite, groupb, dokillb, collided)
        if touched:
            crashed[sprite] = touched
            if dokilla:
                sprite.kill()
    return crashed


def spritecollideany(sprite: Any, group: Any, collided: Any = None) -> Any:
    """One sprite of `group` that touches `sprite`, or None."""
    for other in group:
        if collided(sprite, other) if collided is not None else _touching(sprite.rect, other.rect):
            return other
    return None
