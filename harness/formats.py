"""Static grammars, never supplied by model text."""
import json
def grammar(mode):
    q=json.dumps
    conf='"0." [0-9] [0-9]? | "1.0" | "0"'
    if mode=='repair':
        root=q('{"diagnosis":"')+' cause '+q('","lesson":"')+' label '+q('","confidence":')+' conf '+q(',"expression":"')+' expr '+q('"}')
        return '\n'.join(['root ::= '+root,'cause ::= [a-zA-Z0-9 ,.:()_=<>+&/-]{8,72}',
            'label ::= "width" | "guard" | "lookup" | "overflow" | "alignment" | "state"',
            'conf ::= '+conf,'expr ::= [a-zA-Z0-9 _&|^<>=!().{}-]+'])
    if mode=='loop':
        return '\n'.join(['root ::= '+q('{"confidence":')+' conf '+q(',"body":"')+' code '+q('"}'),
            'conf ::= '+conf,
            'code ::= [a-z0-9A-F _&|^<>=!+*;(){}\\x5B\\x5D-]+'])
    if mode in ('fold-first','cell-first'):
        lines=grammar(mode.replace('first','repair')).splitlines()
        lines[0]='root ::= '+q('{"confidence":')+' conf '+q(',"body":"')+' block '+q('"}')
        return '\n'.join(lines)
    if mode in ('fold-repair','cell-repair'):
        root=q('{"diagnosis":"')+' cause '+q('","confidence":')+' conf '+q(',"body":"')+' block '+q('"}')
        return '\n'.join(['root ::= '+root,'conf ::= '+conf,'cause ::= [a-zA-Z0-9 .,-]{8,48}',
            'block ::= stmt+',
            'stmt ::= dst "=" expr ";" | "if(" expr "){" block "}" ("else{" block "}")? | "continue;" | "break;"',
            'dst ::= [abst]' if mode=='cell-repair' else 'dst ::= [ast]',
            'expr ::= atom (op atom)*',
            'atom ::= dst | [xin] | [0-9]+ | "0x" [a-f0-9]+ | "(" expr ")"',
            'op ::= "+" | "-" | "*" | "&" | "^" | "|" | "<<" | ">>" | "==" | "!=" | "<=" | ">=" | "<" | ">" | "&&" | "||"'])
    if mode in ('value','state'):
        target='s' if mode=='value' else 't'
        lines=grammar('cell-first').splitlines()
        lines[4]='stmt ::= "'+target+'=" expr ";" | "if(" expr "){" block "}else{" block "}"'
        lines[5]='dst ::= [abx]'
        lines[7]=lines[7].replace(' | [xin]','')
        return '\n'.join(lines)
    raise ValueError('unknown mode')
