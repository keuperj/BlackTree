"""Normalize final TeX/BibTeX/Biber transcript messages; locations are optional."""
import re


def parse_log(log,files):
    issues=[];stack=[];lines=log.splitlines();i=0
    while i<len(lines):
        raw=lines[i];i+=1;s=raw.strip();file=next((x for x in reversed(stack) if x),None)
        line=end=None;message=s
        located=re.match(r'^(.*?):(\d+):\s*(.+)',s)
        if located:
            path,num,message=located.groups();file=path.removeprefix('./');line=int(num)
            severity='warning' if re.search(r'\bwarning\b',message,re.I) else 'error'
        elif s.startswith('!'):
            severity='error';message=s[1:].strip()
            for detail in lines[i:i+12]:
                if detail.startswith('!'): break
                loc=re.match(r'l\.(\d+)\b',detail.strip())
                if loc: line=int(loc[1]);break
        elif re.match(r'^(?:(?:LaTeX|Package|Class|Module|pdfTeX|LuaTeX|LaTeX3)\b.*?\bWarning\b|(?:Over|Under)full \\[hv]box|Warning--|(?:\[.*?\].*?\b)?WARN\s+-)',s,re.I):
            severity='warning'
            # TeX wraps long warnings and package continuations onto further lines.
            while i<len(lines) and (re.match(r'^\([\w@.-]+\)\s+',lines[i]) or (len(raw)>=78 and re.match(r'^[\w\s]',lines[i]) and lines[i].strip() and not re.search(r'Warning|Error',lines[i]))):
                raw=lines[i];i+=1;message+=' '+re.sub(r'^\([\w@.-]+\)\s*','',raw).strip()
        elif re.search(r'\bERROR\s+-|^I couldn\x27t open|^.*---line \d+ of file ',s):
            severity='error'
        else:
            # Parenthesized inputs can open and close on the same line. Track
            # system/generated files too, without making them navigable.
            for token in re.finditer(r'\(([^\s()]+\.[\w]+)|([()])',raw):
                if token[1]: stack.append(token[1].removeprefix('./'))
                elif token[2]=='(': stack.append(None)
                elif stack: stack.pop()
            continue
        pos=re.search(r'\b(?:input line|at lines?|on lines?)\s+(\d+)(?:--(\d+))?',message,re.I)
        if pos and line is None: line=int(pos[1]);end=int(pos[2] or line)
        bib=re.search(r'---line (\d+) of file (\S+)',message)
        if bib: file=bib[2];line=int(bib[1])
        if file not in files: file=None;line=end=None
        issues.append(dict(severity=severity,message=message,file=file,line=line,end_line=end or line))
    return issues