import time
V=time.strftime('%Y%m%d%H%M')
t=open('page.tpl.html').read()
t=t.replace('%%HEADERCSS%%',open('hdrcss.txt').read()).replace('%%HEADER%%',open('header.html').read()).replace('%%FOOTER%%',open('footer.html').read()).replace('%%V%%',V)
open('index.html','w').write(t)
a=open('ai.js').read()
import re
a=re.sub(r"importScripts\('engine.js\?v=[^']*'\)","importScripts('engine.js?v=%s')"%V,a); open('ai.js','w').write(a)
print('built',V,len(t))
