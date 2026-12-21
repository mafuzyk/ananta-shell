"""Read and edit labwc rc.xml, keeping user elements, comments and key commands."""
import re
import shlex
from xml.dom import minidom
from xml.parsers.expat import ExpatError

import portable_config as config


# A setting may be written as an attribute of its section or a child element.
SCHEMA = (
    ('Decoração', 'theme/name', 'Tema das janelas', ''),
    ('Decoração', 'theme/cornerRadius', 'Raio dos cantos', 8, 0, 100),
    ('Decoração', 'theme/keepBorder', 'Manter a borda', True),
    ('Decoração', 'theme/titlebar/showTitle', 'Mostrar título da janela', True),
    ('Decoração', 'theme/dropShadows', 'Sombras nas janelas', False),
    ('Decoração', 'theme/dropShadowsOnTiled', 'Sombras nas janelas lado a lado', False),
    ('Foco', 'focus/followMouse', 'Foco segue o ponteiro', False),
    ('Foco', 'focus/followMouseRequiresMovement', 'Exigir movimento do ponteiro', True),
    ('Foco', 'focus/raiseOnFocus', 'Trazer a janela em foco para a frente', False),
    ('Foco', 'focus/raiseOnFocusDelay', 'Atraso ao trazer para a frente (ms)', 0, 0, 10000),
    ('Áreas de trabalho', 'desktops/number', 'Quantidade de áreas de trabalho', 1, 1, 99),
    ('Áreas de trabalho', 'desktops/prefix', 'Prefixo das áreas de trabalho', 'Workspace'),
    ('Áreas de trabalho', 'desktops/popupTime', 'Duração do indicador (ms)', 1000, 0, 30000),
    ('Menus', 'menu/showIcons', 'Mostrar ícones nos menus', True),
    ('Menus', 'menu/ignoreButtonReleasePeriod', 'Ignorar soltura do botão por (ms)', 250, 0, 5000),
)
LABELS = {'menu':'Atalho do menu', 'controls':'Atalho dos controles', 'notices':'Atalho das notificações',
          'settings':'Atalho dos ajustes', 'power-menu':'Atalho do menu de energia'}


def _children(node, name):
    if node is None:
        return []
    return [el for el in node.childNodes if el.nodeType == el.ELEMENT_NODE and el.localName == name]


def _append(node, name, text=None):
    doc = node.ownerDocument
    item = doc.createElement(name)
    if text is not None:
        item.appendChild(doc.createTextNode(text))
    depth = 1
    parent = node.parentNode
    while parent and parent.nodeType == parent.ELEMENT_NODE:
        depth += 1
        parent = parent.parentNode
    tail = node.lastChild
    if not tail or tail.nodeType != tail.TEXT_NODE or tail.data.strip():
        tail = node.appendChild(doc.createTextNode('\n'+'  '*(depth-1)))
    node.insertBefore(doc.createTextNode('\n'+'  '*depth),tail)
    node.insertBefore(item,tail)
    return item


def _section(root, path, create=False):
    for name in path:
        items = _children(root,name)
        if len(items) > 1:
            raise ValueError(f'Seção repetida no labwc: {name}.')
        if not items and not create:
            return None
        root = items[0] if items else _append(root,name)
    return root


def _scalar(parent, name, value=None):
    if parent is None:
        return None
    node = _section(parent,[name])
    if parent.hasAttribute(name):
        if node is not None:
            raise ValueError(f'Opção duplicada no labwc: {name}.')
        if value is not None:
            parent.setAttribute(name,value)
        return parent.getAttribute(name)
    if node is None:
        if value is not None:
            _append(parent,name,value)
        return None
    parts = [c for c in node.childNodes if c.nodeType != c.COMMENT_NODE]
    if len(parts)>1 or (parts and parts[0].nodeType not in (node.TEXT_NODE,node.CDATA_SECTION_NODE)):
        raise ValueError(f'Opção complexa no labwc: {name}.')
    if value is not None:
        if parts:
            parts[0].data = value
        else:
            node.appendChild(node.ownerDocument.createTextNode(value))
    return parts[0].data.strip() if parts else ''


def _bindings(root):
    keyboard = _section(root,['keyboard'])
    reserved = set()
    if _children(keyboard,'default'):
        reserved.update(map(config._labwc_norm,config.LABWC_DEFAULT_KEYS))
    slots = {}
    for bind in _children(keyboard,'keybind'):
        key = bind.getAttribute('key')
        actions = _children(bind,'action')
        if len(actions)==1 and actions[0].getAttribute('name').lower()=='execute':
            try:
                args = shlex.split(actions[0].getAttribute('command'))
            except ValueError:
                args = []
            if (len(args)==3 and args[0].rsplit('/',1)[-1]=='ananta-labwc' and args[1]=='action'
                    and args[2] in LABELS and key):
                slot = 'shortcut_'+args[2].replace('-','_')
                if slot in slots:
                    raise ValueError('Atalho duplicado na configuração do labwc.')
                slots[slot] = (bind,LABELS[args[2]])
                continue
        reserved.update(config._labwc_norm(k) for k in key.split(','))
    return slots,reserved


def _parse(text, filename):
    if (filename != 'rc.xml' or not isinstance(text,str) or len(text.encode())>config.LIMIT
            or re.search(r'<!DOCTYPE|<!ENTITY',text,re.I)):
        raise ValueError('Arquivo de configuração do labwc inválido.')
    try:
        doc = minidom.parseString(text)
    except (ExpatError,RecursionError) as error:
        raise ValueError('XML inválido.') from error
    root = doc.documentElement
    if root.tagName != 'labwc_config':
        raise ValueError('A configuração do labwc precisa usar <labwc_config>.')
    return root


def _rows(root, slots):
    rows = []
    for group,path,label,default,*bounds in SCHEMA:
        *section,name = path.split('/')
        parent = _section(root,section)
        raw = _scalar(parent,name)
        kind = {bool:'bool',int:'int',str:'text'}[type(default)]
        value = default
        if raw is not None:
            if kind == 'bool':
                if raw.lower() not in ('yes','true','1','on','no','false','0','off'):
                    raise ValueError(f'Valor inválido no labwc: {name}.')
                value = raw.lower() in ('yes','true','1','on')
            elif kind == 'int':
                value = int(raw)
            else:
                value = raw
        if path=='desktops/number':
            names = _children(_section(parent,['names']),'name')
            if names:
                if raw is not None:
                    raise ValueError('Use nomes ou quantidade de áreas de trabalho no labwc.')
                value = bounds[0] = len(names)
        row = dict(group=group,key=path.replace('/','_'),label=label,value=value,type=kind)
        if bounds:
            row.update(min=bounds[0],max=bounds[1])
        rows.append(row)
    for key,(bind,label) in slots.items():
        rows.append(dict(group='Atalhos',key=key,label=label,value=bind.getAttribute('key'),type='text',
                         hint='Use W para Super, A para Alt, C para Ctrl e S para Shift. Ex.: W-S-a.'))
    return rows


def fields(text, *, filename, outputs):
    root = _parse(text,filename)
    return _rows(root,_bindings(root)[0])


def render(text, changes, *, filename, outputs):
    root = _parse(text,filename)
    slots,reserved = _bindings(root)
    rows = {row['key']:row for row in _rows(root,slots)}
    if not isinstance(changes,dict) or changes.keys()-rows.keys():
        raise ValueError('Opção desconhecida no labwc.')
    paths = {path.replace('/','_'):path.split('/') for _,path,*_ in SCHEMA}
    dirty = False
    for key,(bind,_) in slots.items():
        if key not in changes or changes[key]==bind.getAttribute('key'):
            reserved.add(config._labwc_norm(bind.getAttribute('key')))
    for key,value in changes.items():
        row = rows[key]
        if type(value) is not type(row['value']) or (row['type']=='int' and not row['min']<=value<=row['max']):
            raise ValueError('Confira os valores dos campos alterados.')
        if value==row['value']:
            continue
        dirty = True
        if key=='theme_name' and value=='':
            theme = _section(root,['theme'])
            if theme.hasAttribute('name'):
                theme.removeAttribute('name')
            else:
                theme.removeChild(_section(theme,['name']))
            continue
        if isinstance(value,str) and (not value.strip() or len(value)>128 or not value.isprintable()
                                     or '/' in value or '\\' in value or value in ('.','..')):
            raise ValueError('Texto inválido no labwc.')
        if key in slots:
            mods = value.upper().split('-')[:-1]
            combo = config._labwc_norm(value)
            if (not re.fullmatch(r'(?:[WACSHM]-)+[A-Za-z0-9_]+',value) or len(set(mods))!=len(mods)
                    or combo in reserved):
                raise ValueError('Atalho inválido ou já em uso no labwc.')
            reserved.add(combo)
            slots[key][0].setAttribute('key',value)
            continue
        *section,name = paths[key]
        parent = _section(root,section,create=True)
        if key=='desktops_number':
            names = _section(parent,['names'])
            if _children(names,'name'):
                prefix = changes.get('desktops_prefix',rows['desktops_prefix']['value'])
                for i in range(row['value']+1,value+1):
                    _append(names,'name',f'{prefix} {i}')
                continue
        raw = ('yes' if value else 'no') if type(value) is bool else str(value)
        _scalar(parent,name,raw)
    if not dirty:
        return text
    declaration = re.match(r'\s*<\?xml\s.*?\?>',text,re.S)
    lines = [declaration.group(0)] if declaration else []
    lines.extend(node.toxml() for node in root.ownerDocument.childNodes)
    return '\n'.join(lines)+('\n' if text.endswith('\n') else '')
