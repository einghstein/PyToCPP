---
title: Markdown in short
weight: 1
tags: code
toc: true
---
## Text

Words are *slanted*, **strong**, _slanted_ too, but snake_case_names are left alone.
Escape \*stars\*, use &copy; entities & plain ampersands; 1 < 2 and `` a ` tick ``.

### Links

A [reference link][ref], a [Short] one, [nested [brackets]](/posts/hello-world/) and ![a *picture*](/img/x.png).

[ref]: https://example.com/ref  "A reference"
[short]: </about/>

![Photo](/img/photo.jpg "The caption")

### Tables

| Name | Amount | Note |
|:-----|-------:|:----:|
| `a|b` | 10 | *yes* |
| c \| d | 2,500 |
| <b>e</b> | 3 | x | too many |

Not a table | at all
here

## Blocks

* one
* two

  loose

* three

***

{{< video id="42" title="A film" >}}
{{< unknown thing="1" >}}

<div class="raw">
<p>raw <em>HTML</em></p>
</div>

7) seven
8) eight
