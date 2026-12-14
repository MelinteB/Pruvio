import json, pathlib, re, sys, subprocess
root=pathlib.Path(sys.argv[1])
manifest=pathlib.Path('docs/PRODUCTION_INTEGRATION_7187.md')
doc=manifest.read_text()
decisions=json.loads(pathlib.Path('docs/release-integration-decisions.json').read_text())
pattern=re.compile(r'^<<<<<<<[^\n]*\n(.*?)^\|\|\|\|\|\|\|[^\n]*\n(.*?)^=======\n(.*?)^>>>>>>>[^\n]*\n', re.M|re.S)
for name, choices in decisions.items():
    marker='- [ ] '+chr(96)+name+chr(96)
    if marker not in doc:
        continue
    path=pathlib.Path(name)
    if path.is_absolute() or '..' in path.parts or not name.startswith('backend/'):
        raise ValueError('Unsafe source path')
    src=(root/path).read_text()
    matches=list(pattern.finditer(src))
    if len(matches)!=len(choices):
        raise ValueError(f'{name}: expected {len(choices)} conflicts, got {len(matches)}')
    index=iter(choices)
    def resolve(match):
        choice=next(index)
        if choice=='main':return match.group(1)
        if choice=='stage':return match.group(3)
        if isinstance(choice,dict) and set(choice)=={'text'}:return choice['text']
        raise ValueError(f'Unexpected choice {choice}')
    result=pattern.sub(resolve,src)
    if re.search(r'^(<<<<<<<|=======|>>>>>>>|\|\|\|\|\|\|\|)',result,re.M):
        raise ValueError(f'{name}: unresolved conflict markers')
    path.write_text(result)
    subprocess.run(['git','add','--',name],check=True)
    doc=doc.replace(marker,marker.replace('[ ]','[x]'))
    print('Reconciled '+name)
manifest.write_text(doc)
subprocess.run(['git','add','--',str(manifest)],check=True)
