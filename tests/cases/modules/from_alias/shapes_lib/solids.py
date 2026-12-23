class Box:
    def __init__(self, w, h, d):
        self.dims = (w, h, d)

    def volume(self):
        w, h, d = self.dims
        return w * h * d


def biggest(boxes):
    return max(boxes, key=Box.volume)


LIMIT = 100
