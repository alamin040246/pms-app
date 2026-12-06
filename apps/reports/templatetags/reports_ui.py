from django import template

register = template.Library()


@register.filter
def starts_with_total(value) -> bool:
    return str(value).startswith("Total")


@register.filter
def index(seq, i):
    try:
        return seq[int(i)]
    except (IndexError, TypeError, ValueError):
        return ""