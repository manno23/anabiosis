# open-loop group commit: chain of d durable service domains, each must flush before forwarding and before replying.
# Same model for both: domain flushes every max(window,flush) if anything pending; a message released when the flush that covers it ends.
import random,heapq,statistics as S
def run(d,win,flush=.1,hop=.03,rate=10,n=6000,seed=1):   # ms, req/ms
    rnd=random.Random(seed);t=0;ev=[];seq=0;done=[];start={}
    path=list(range(d))+list(range(d-2,-1,-1))           # 2d-1 commits
    for i in range(n):
        t+=rnd.expovariate(rate);start[i]=t;heapq.heappush(ev,(t,seq,'arr',i,0));seq+=1
    pend=[[] for _ in range(d)];busy=[False]*d;armed=[False]*d
    while ev:
        t,_,k,a,b=heapq.heappop(ev)
        if k=='arr':
            D=path[b];pend[D].append((a,b))
            if not busy[D] and not armed[D]: armed[D]=True;heapq.heappush(ev,(t+win,seq,'go',D,0));seq+=1
        elif k=='go':
            armed[a]=False;busy[a]=True;batch=pend[a];pend[a]=[];heapq.heappush(ev,(t+flush,seq,'fl',a,batch));seq+=1
        else:
            busy[a]=False
            for i,h in b:
                if h+1==len(path): done.append(t-start[i])
                else: heapq.heappush(ev,(t+hop,seq,'arr',i,h+1));seq+=1
            if pend[a]: armed[a]=True;heapq.heappush(ev,(t+win,seq,'go',a,0));seq+=1
    done.sort();return done[len(done)//2],done[int(.99*len(done))]
print('chain depth, commits on path, median/p99 ms at 10k req/s, flush 0.1 ms, hop 0.03 ms')
for d in(1,2,3,5):print(d,2*d-1,*('win %.1f: %.2f/%.2f'%((w,)+run(d,w)) for w in(0,.1,1)), 'flush 1ms win0: %.2f/%.2f'%run(d,0,flush=1))
