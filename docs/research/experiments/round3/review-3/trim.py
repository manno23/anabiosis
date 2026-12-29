import re
f='/home/claude/anabiosis/docs/research/round3/review-3-durable-step.md'
t=open(f).read()
def cut(a,b=''):
    global t
    assert t.count(a)==1,(t.count(a),a[:50]); t=t.replace(a,b)
def span(a,z,b=''):
    global t
    i=t.index(a); j=t.index(z,i); t=t[:i]+b+t[j:]
span('**Trusted base.**','## 2. Failure')
span('| "Goal 7: met on paper"','| "By default a remote','| "Goal 7: met on paper" | Not until regions join the commit (F1) |\n| "Goal 1: met on paper" | About a dozen transition rules, and §2\'s own sizes sum to 23,000 to 29,000 trusted lines |\n')
span('**Also Important:**\n\n- Cross-domain','## 4.','**Also Important.** Cross-domain cycles leak, and with class `s` they survive every\nrestart. Parent links across hosts need leases too: during a partition, "ending a\nparent ends its children" cannot happen.\n\n')
span('- **Durable deadlock (Minor)**','- **Choosing')
cut(' No inference or default is offered.')
cut('- "Pinned to code hash" is not a distinction. Hash-named frames are how a serialised continuation normally works.\n')
cut(' The owner should hear it in those words.')
cut('- Class `q` has no cost estimate at all.\n- The block-size sweep is honest and labelled correctly.\n','- Class `q` has no cost estimate at all.\n')
cut(' Banning global speculation\nbetween strangers is right. Banning it between domains that trust each other discards\nthe main known remedy.',' Banning global speculation\nbetween strangers is right; between domains that trust each other it discards the main remedy.')
cut('- Messages are "stamped `inc(D)`", but no rule reads the stamp.\n')
span('A collective across several devices','§11\'s third test','For vendor code the bound is only a timeout, and on a `ResetOnly` device a timeout\ndestroys the whole fault set. ')
cut(' Old IR versions must also stay loadable while any\nimage names them.')
cut('\n"Tried and failed" would be too strong. Durable','\nDurable')
cut(' The logic is not.')
cut(' It cannot see any of F1, F2, F4 or F11.',' It cannot see F1, F2, F4 or F11.')
cut('- Later work states the problem directly: conservative durable execution has latency that grows with depth, and speculation cuts it by up to ten times [6].\n','- Later work reports the same problem: latency grows with depth, and speculation cuts it by up to ten times [6].\n')
open(f,'w').write(t)
