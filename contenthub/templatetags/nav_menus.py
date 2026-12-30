from django import template

from contenthub import navmenu

register = template.Library()


@register.simple_tag(takes_context=True)
def employee_menu(context):
    section = context.get('section')
    return [{'name': g, 'items': [{'key': k, 'label': label, 'icon': icon, 'url': _url(name, args), 'active': section in sections}
                                  for k, label, icon, name, args, sections in items]}
            for g, items in navmenu.employee_grouped()]


@register.simple_tag
def home_order(key):
    return navmenu.home_order(key)


def _url(name, args):
    from django.urls import reverse
    return reverse(name, args=args)


@register.simple_tag(takes_context=True)
def cm_menu(context):
    request = context.get('request')
    if request is None or not request.user.is_authenticated:
        return []
    return navmenu.cm_menu(request, context.get('record'))
