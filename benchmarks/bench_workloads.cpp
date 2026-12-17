#include "mring.h"
#include "mring_zc.h"
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <thread>
#include <vector>
#include <numeric>
#include <ctime>
#include <string>
#include <fstream>
#if defined(_WIN32)
#define NOMINMAX
#include <windows.h>
#elif defined(__linux__)
#include <sched.h>
#endif
#ifdef MRING_HAVE_BOOST
#include <boost/lockfree/spsc_queue.hpp>
#endif

using C=std::chrono::steady_clock;
struct Item { uint64_t id; unsigned char payload[256]; };
static size_t mem_factor=1; static uint32_t cap; static size_t bytes,batch; static uint64_t samples; static std::string workload,impl;
struct Queue {
 virtual ~Queue(){}; virtual bool push(const unsigned char*)=0; virtual bool pop(unsigned char*)=0;
 virtual size_t pushn(const unsigned char*p,size_t n){size_t i=0;while(i<n&&push(p+i*bytes))++i;return i;}
 virtual size_t popn(unsigned char*p,size_t n){size_t i=0;while(i<n&&pop(p+i*bytes))++i;return i;}
 virtual size_t ctl()const=0; virtual size_t storage()const{return size_t(cap)*bytes;}
};
static void pattern(unsigned char*p,uint64_t id){for(size_t i=0;i<bytes;i++)p[i]=(unsigned char)((id*0x9e3779b97f4a7c15ULL+(i+1)*0x6a09e667f3bcc909ULL)>>(8*(i%8)));}
static bool check(const unsigned char*p,uint64_t id){for(size_t i=0;i<bytes;i++)if(p[i]!=(unsigned char)((id*0x9e3779b97f4a7c15ULL+(i+1)*0x6a09e667f3bcc909ULL)>>(8*(i%8))))return false;return true;}
static bool pin(const char*e){const char*s=getenv(e);if(!s||!*s)return true;unsigned long n=strtoul(s,0,10);
#if defined(_WIN32)
return n<sizeof(DWORD_PTR)*8&&SetThreadAffinityMask(GetCurrentThread(),DWORD_PTR(1)<<n)!=0;
#elif defined(__linux__)
cpu_set_t x;CPU_ZERO(&x);if(n>=CPU_SETSIZE)return false;CPU_SET(n,&x);return sched_setaffinity(0,sizeof(x),&x)==0;
#else
(void)n;return false;
#endif
}
struct Ring:Queue{mring_t r;std::vector<unsigned char>s; Ring():s(size_t(cap)*bytes){if(mring_init(&r,s.data(),s.size(),cap,bytes)!=MRING_OK)throw 1;}bool push(const unsigned char*p){return mring_push(&r,p)==MRING_OK;}bool pop(unsigned char*p){return mring_pop(&r,p)==MRING_OK;}size_t pushn(const unsigned char*p,size_t n){size_t z=0;mring_push_many(&r,p,n,&z);return z;}size_t popn(unsigned char*p,size_t n){size_t z=0;mring_pop_many(&r,p,n,&z);return z;}size_t ctl()const{return sizeof(r);}};
struct ZRing:Queue{mring_zc_t r;std::vector<unsigned char>s;ZRing():s(size_t(cap)*bytes){if(mring_zc_init(&r,s.data(),s.size(),cap,bytes,7)!=MRING_ZC_OK)throw 1;}bool push(const unsigned char*p){return pushn(p,1)==1;}bool pop(unsigned char*p){return popn(p,1)==1;}size_t pushn(const unsigned char*p,size_t n){mring_zc_lease_t l;if(mring_zc_write_reserve(&r,n,0,&l)!=MRING_ZC_OK)return 0;size_t k=l.count,off=0;for(size_t a=0;a<l.span_count;a++){size_t z=l.spans[a].count*bytes;memcpy(l.spans[a].data,p+off,z);off+=z;}return mring_zc_write_commit(&r,&l,k)==MRING_ZC_OK?k:0;}size_t popn(unsigned char*p,size_t n){mring_zc_lease_t l;if(mring_zc_read_reserve(&r,n,0,&l)!=MRING_ZC_OK)return 0;size_t k=l.count,off=0;for(size_t a=0;a<l.span_count;a++){size_t z=l.spans[a].count*bytes;memcpy(p+off,l.spans[a].data,z);off+=z;}return mring_zc_read_release(&r,&l,k)==MRING_ZC_OK?k:0;}size_t ctl()const{return sizeof(r);}};
struct Ref:Queue{std::vector<unsigned char>s;std::atomic<uint64_t>h{0},t{0};Ref():s(size_t(cap)*bytes){}bool push(const unsigned char*p){auto a=h.load(std::memory_order_relaxed),b=t.load(std::memory_order_acquire);if(a-b>=cap)return false;memcpy(s.data()+(a%cap)*bytes,p,bytes);h.store(a+1,std::memory_order_release);return true;}bool pop(unsigned char*p){auto a=t.load(std::memory_order_relaxed),b=h.load(std::memory_order_acquire);if(a==b)return false;memcpy(p,s.data()+(a%cap)*bytes,bytes);t.store(a+1,std::memory_order_release);return true;}size_t ctl()const{return sizeof(h)+sizeof(t);}};
struct Mtx:Queue{std::vector<unsigned char>s;size_t h=0,t=0,n=0;std::mutex m;Mtx():s(size_t(cap)*bytes){}bool push(const unsigned char*p){std::lock_guard<std::mutex>g(m);if(n==cap)return false;memcpy(s.data()+h*bytes,p,bytes);h=(h+1)%cap;n++;return true;}bool pop(unsigned char*p){std::lock_guard<std::mutex>g(m);if(!n)return false;memcpy(p,s.data()+t*bytes,bytes);t=(t+1)%cap;n--;return true;}size_t ctl()const{return sizeof(*this);}};
#ifdef MRING_HAVE_BOOST
struct Bst:Queue{boost::lockfree::spsc_queue<Item>q;Bst():q(cap){}bool push(const unsigned char*p){if(bytes>sizeof(Item::payload))return false;Item x={};x.id=0;memcpy(x.payload,p,bytes);return q.push(x);}bool pop(unsigned char*p){Item x;if(!q.pop(x))return false;memcpy(p,x.payload,bytes);return true;}size_t ctl()const{return sizeof(q);}size_t storage()const{return size_t(cap)*sizeof(Item);}};
// Fair comparison adapter: store exactly the logical payload size, without the
// fixed 256-byte benchmark wrapper or its unused bytes. This remains a separate
// experimental backend; the frozen boost backend above is unchanged.
template<size_t N> struct BoostPayloadItem { unsigned char payload[N]; };
template<size_t N> struct BstPayloadSized:Queue {
 boost::lockfree::spsc_queue<BoostPayloadItem<N> > q;
 BstPayloadSized():q(cap){}
 bool push(const unsigned char*p){BoostPayloadItem<N>x={};memcpy(x.payload,p,bytes);return q.push(x);}
 bool pop(unsigned char*p){BoostPayloadItem<N>x;if(!q.pop(x))return false;memcpy(p,x.payload,bytes);return true;}
 size_t ctl()const{return sizeof(q);}
 size_t storage()const{return size_t(cap+1)*sizeof(BoostPayloadItem<N>);}
};
static Queue* make_boost_payload_sized(){
 switch(bytes){case 1:return new BstPayloadSized<1>();case 8:return new BstPayloadSized<8>();case 32:return new BstPayloadSized<32>();case 64:return new BstPayloadSized<64>();case 256:return new BstPayloadSized<256>();default:return nullptr;}
}
#endif
static Queue* make(){if(impl=="ring"||impl=="single-context"||impl=="corrected")return new Ring;if(impl=="zero-copy")return new ZRing;if(impl=="conventional")return new Ref;if(impl=="mutex")return new Mtx;
#ifdef MRING_HAVE_BOOST
if(impl=="boost")return new Bst;
if(impl=="boost_specialized")return make_boost_payload_sized();
#endif
return nullptr;}
struct Stats{std::vector<double>lat,occ;std::atomic<uint64_t>fail_push{0},fail_pop{0},drop{0};uint64_t ok=0;std::vector<double>producer_lateness;std::string occ_method="lagging_event_counter_clamped_approximate";};
static void report(Queue&q,Stats&x,uint64_t elapsed,uint64_t offered=0){std::sort(x.lat.begin(),x.lat.end());auto quant=[&](double p){return x.lat.empty()?0.0:x.lat[std::min(x.lat.size()-1,size_t(p*(x.lat.size()-1)))];};double mean=x.lat.empty()?0:std::accumulate(x.lat.begin(),x.lat.end(),0.0)/x.lat.size(),sd=0;for(double a:x.lat)sd+=(a-mean)*(a-mean);sd=x.lat.empty()?0:sqrt(sd/x.lat.size());std::sort(x.occ.begin(),x.occ.end());std::sort(x.producer_lateness.begin(),x.producer_lateness.end());auto oq=[&](double p){return x.occ.empty()?0.0:x.occ[std::min(x.occ.size()-1,size_t(p*(x.occ.size()-1)))];};const char*raw=getenv("MRING_BENCH_RAW_SAMPLES");if(raw){std::ofstream f(raw);f<<"sample_type,value\n";for(double z:x.lat)f<<"latency_ns,"<<z<<"\n";for(double z:x.occ)f<<"occupancy_approx,"<<z<<"\n";for(double z:x.producer_lateness)f<<"producer_lateness_ns,"<<z<<"\n";}double secs=elapsed*1e-9;printf("{\"impl\":\"%s\",\"workload\":\"%s\",\"capacity\":%u,\"payload\":%zu,\"batch\":%zu,\"latency_samples\":%zu,\"min_ns\":%.1f,\"median_ns\":%.1f,\"mean_ns\":%.1f,\"sd_ns\":%.1f,\"p95_ns\":%.1f,\"p99_ns\":%.1f,\"p999_ns\":%.1f,\"max_ns\":%.1f,\"occupancy_samples\":%zu,\"producer_lateness_samples\":%zu,\"producer_lateness_p95_ns\":%.1f,\"occupancy_method\":\"%s\",\"occupancy_min\":%.1f,\"occupancy_median\":%.1f,\"occupancy_p95\":%.1f,\"occupancy_max\":%.1f,\"failed_push\":%llu,\"failed_pop\":%llu,\"dropped\":%llu,\"items\":%llu,\"offered_rate_per_second\":%llu,\"items_per_second\":%.1f,\"bytes_per_second\":%.1f,\"elapsed_ns\":%llu,\"cpu_seconds\":%.6f,\"control_bytes\":%zu,\"payload_storage_bytes\":%zu,\"status\":\"%s\"}\n",impl.c_str(),workload.c_str(),cap,bytes,batch,x.lat.size(),quant(0),quant(.5),mean,sd,quant(.95),quant(.99),quant(.999),x.lat.empty()?0:x.lat.back(),x.occ.size(),x.producer_lateness.size(),x.producer_lateness.empty()?0.0:x.producer_lateness[std::min(x.producer_lateness.size()-1,size_t(.95*(x.producer_lateness.size()-1)))],x.occ_method.c_str(),oq(0),oq(.5),oq(.95),oq(1),(unsigned long long)x.fail_push.load(),(unsigned long long)x.fail_pop.load(),(unsigned long long)x.drop.load(),(unsigned long long)x.ok,(unsigned long long)offered,secs?x.ok/secs:0,secs?x.ok*bytes/secs:0,(unsigned long long)elapsed,double(clock())/CLOCKS_PER_SEC,q.ctl()*mem_factor,q.storage()*mem_factor,x.ok?"verified":"invalid");}
static int single(Queue&q,Stats&x){std::vector<unsigned char>a(bytes),b(bytes);for(uint64_t i=0;i<samples;i++){auto st=C::now();pattern(a.data(),i);if(!q.push(a.data())||!q.pop(b.data())||!check(b.data(),i))return 2;x.lat.push_back(std::chrono::duration<double,std::nano>(C::now()-st).count());x.ok++;}return 0;}
static int saturated(Queue&q,Stats&x){std::atomic<bool>bad{false};std::atomic<int>depth{0};std::vector<C::time_point>scheduled(samples);auto st=C::now();std::thread p([&]{pin("MRING_BENCH_PRODUCER_CPU");std::vector<unsigned char>a(bytes);for(uint64_t i=0;i<samples&&!bad;i++){pattern(a.data(),i);scheduled[i]=C::now();while(!q.push(a.data())){x.fail_push++;std::this_thread::yield();}depth.fetch_add(1,std::memory_order_relaxed);}});std::thread c([&]{pin("MRING_BENCH_CONSUMER_CPU");std::vector<unsigned char>b(bytes);for(uint64_t i=0;i<samples&&!bad;i++){while(!q.pop(b.data())){x.fail_pop++;std::this_thread::yield();}auto now=C::now();if(!check(b.data(),i))bad=true;x.lat.push_back(std::chrono::duration<double,std::nano>(now-scheduled[i]).count());int d=depth.fetch_sub(1,std::memory_order_relaxed)-1;x.occ.push_back(std::max(0,std::min(int(cap),d)));x.ok++;}});p.join();c.join();if(bad)return 2;report(q,x,std::chrono::duration_cast<std::chrono::nanoseconds>(C::now()-st).count());return 0;}
static int pingpong(Queue&a,Queue&b,Stats&x){std::atomic<bool>bad{false};std::thread peer([&]{pin("MRING_BENCH_CONSUMER_CPU");std::vector<unsigned char>v(bytes);for(uint64_t i=0;i<samples&&!bad;i++){while(!a.pop(v.data()))std::this_thread::yield();if(!check(v.data(),i)){bad=true;break;}pattern(v.data(),i);while(!b.push(v.data()))std::this_thread::yield();}});pin("MRING_BENCH_PRODUCER_CPU");std::vector<unsigned char>v(bytes);auto st=C::now();for(uint64_t i=0;i<samples&&!bad;i++){pattern(v.data(),i);auto t=C::now();while(!a.push(v.data()))std::this_thread::yield();while(!b.pop(v.data()))std::this_thread::yield();auto e=C::now();if(!check(v.data(),i))bad=true;x.lat.push_back(std::chrono::duration<double,std::nano>(e-t).count());x.ok++;}peer.join();if(bad)return 2;mem_factor=2;report(a,x,std::chrono::duration_cast<std::chrono::nanoseconds>(C::now()-st).count());return 0;}
static int paced(Queue&q,Stats&x,double rate,uint64_t burst=1,uint64_t idle_us=0){
 if(rate<=0||!burst||(burst>1&&idle_us==0))return 64;
 std::vector<C::time_point>times(samples);std::vector<uint64_t>accepted_ids(samples);
 std::atomic<uint64_t>accepted{0};std::atomic<bool>finished{false},bad{false};std::atomic<int>depth{0};
 auto start=C::now();
 std::thread prod([&]{
  pin("MRING_BENCH_PRODUCER_CPU");std::vector<unsigned char>v(bytes);uint64_t ok=0;
  for(uint64_t i=0;i<samples;i++){
   C::time_point due;
   if(burst==1){
    due=start+std::chrono::nanoseconds((uint64_t)(i*1e9/rate));
    std::this_thread::sleep_until(due);while(C::now()<due)std::this_thread::yield();
   }else{
    // Every item in a burst shares the absolute scheduled release time.
    // This preserves the actual burst arrival timeline in latency samples.
    due=start+std::chrono::microseconds((i/burst)*idle_us);
    if(i%burst==0)while(C::now()<due)std::this_thread::yield();
   }
   auto attempt=C::now();
   x.producer_lateness.push_back(std::chrono::duration<double,std::nano>(attempt>due?attempt-due:C::duration::zero()).count());
   pattern(v.data(),i);times[i]=due;accepted_ids[ok]=i;
   if(q.push(v.data())){ok++;accepted.store(ok,std::memory_order_release);depth.fetch_add(1,std::memory_order_relaxed);}
   else{x.fail_push++;x.drop++;}
  }
  finished.store(true,std::memory_order_release);
 });
 std::thread cons([&]{
  pin("MRING_BENCH_CONSUMER_CPU");std::vector<unsigned char>v(bytes);uint64_t i=0;
  while(!finished.load(std::memory_order_acquire)||i<accepted.load(std::memory_order_acquire)){
   if(q.pop(v.data())){
    auto now=C::now();uint64_t id=accepted_ids[i];if(!check(v.data(),id)){bad=true;break;}
    x.lat.push_back(std::chrono::duration<double,std::nano>(now-times[id]).count());i++;x.ok++;
    int d=depth.fetch_sub(1,std::memory_order_relaxed)-1;x.occ.push_back(std::max(0,std::min(int(cap),d)));
   }else{x.fail_pop++;std::this_thread::yield();}
  }
 });
 prod.join();cons.join();if(bad)return 2;
 uint64_t offered_rate=burst==1?(uint64_t)rate:(uint64_t)(burst*1000000.0/idle_us);
 report(q,x,std::chrono::duration_cast<std::chrono::nanoseconds>(C::now()-start).count(),offered_rate);return 0;
}
static int controlled(Queue&q,Stats&x,unsigned percent){x.occ_method="externally_controlled_exact";if(percent==0||percent>100)return 64;size_t target=std::max<size_t>(1,size_t(cap)*percent/100);std::vector<unsigned char>v(bytes);uint64_t produced=0,consumed=0;for(size_t i=0;i<target;i++){pattern(v.data(),produced++);if(!q.push(v.data()))return 2;}auto start=C::now();for(uint64_t i=0;i<samples;i++){auto t=C::now();if(!q.pop(v.data())||!check(v.data(),consumed++))return 3;pattern(v.data(),produced++);if(!q.push(v.data()))return 4;x.lat.push_back(std::chrono::duration<double,std::nano>(C::now()-t).count());x.occ.push_back(double(target));x.ok++;}report(q,x,std::chrono::duration_cast<std::chrono::nanoseconds>(C::now()-start).count());return 0;}
static int nearfull(Queue&q,Stats&x){size_t initial=std::max<size_t>(1,size_t(cap)*9/10);std::vector<unsigned char>v(bytes);std::vector<C::time_point>times(samples);for(size_t i=0;i<initial;i++){pattern(v.data(),i);if(!q.push(v.data()))return 2;}std::atomic<bool>bad{false},ready{false};std::atomic<int>depth{int(initial)};auto start=C::now();std::thread p([&]{pin("MRING_BENCH_PRODUCER_CPU");std::vector<unsigned char>b(bytes);for(uint64_t i=0;i<samples&&!bad;i++){pattern(b.data(),initial+i);times[i]=C::now();for(;;){depth.fetch_add(1,std::memory_order_relaxed);if(q.push(b.data()))break;depth.fetch_sub(1,std::memory_order_relaxed);x.fail_push++;ready.store(true,std::memory_order_release);std::this_thread::yield();}}});std::thread c([&]{pin("MRING_BENCH_CONSUMER_CPU");std::vector<unsigned char>b(bytes);while(!ready.load(std::memory_order_acquire))std::this_thread::yield();for(uint64_t i=0;i<samples&&!bad;i++){while(!q.pop(b.data())){x.fail_pop++;std::this_thread::yield();}auto now=C::now();if(!check(b.data(),i)){bad=true;break;}C::time_point sent=i<initial?start:times[i-initial];x.lat.push_back(std::chrono::duration<double,std::nano>(now-sent).count());int d=depth.fetch_sub(1,std::memory_order_relaxed)-1;x.occ.push_back(std::max(0,std::min(int(cap),d)));x.ok++;if((i&63U)==63U)std::this_thread::sleep_for(std::chrono::microseconds(1));}});p.join();c.join();if(bad)return 2;report(q,x,std::chrono::duration_cast<std::chrono::nanoseconds>(C::now()-start).count());return 0;}
static int backpressure(Queue&q,Stats&x){std::atomic<bool>bad{false};std::atomic<int>depth{0};std::vector<C::time_point>times(samples);auto start=C::now();std::thread p([&]{pin("MRING_BENCH_PRODUCER_CPU");std::vector<unsigned char>v(bytes);for(uint64_t i=0;i<samples&&!bad;i++){pattern(v.data(),i);times[i]=C::now();for(;;){depth.fetch_add(1,std::memory_order_relaxed);if(q.push(v.data()))break;depth.fetch_sub(1,std::memory_order_relaxed);x.fail_push++;std::this_thread::yield();}}});std::thread c([&]{pin("MRING_BENCH_CONSUMER_CPU");std::vector<unsigned char>v(bytes);for(uint64_t i=0;i<samples&&!bad;i++){while(!q.pop(v.data())){x.fail_pop++;std::this_thread::yield();}auto now=C::now();if(!check(v.data(),i))bad=true;x.lat.push_back(std::chrono::duration<double,std::nano>(now-times[i]).count());int d=depth.fetch_sub(1,std::memory_order_relaxed)-1;x.occ.push_back(std::max(0,std::min(int(cap),d)));x.ok++;if((i&63U)==63U)std::this_thread::sleep_for(std::chrono::microseconds(1));}});p.join();c.join();if(bad)return 2;report(q,x,std::chrono::duration_cast<std::chrono::nanoseconds>(C::now()-start).count());return 0;}
static int mixed(Queue&q,Stats&x){static const size_t choices[]={1,4,8,16,64};std::atomic<bool>bad{false};std::atomic<int>depth{0};std::vector<C::time_point>times(samples);auto start=C::now();std::thread p([&]{pin("MRING_BENCH_PRODUCER_CPU");std::vector<unsigned char>v(64*bytes);uint64_t done=0;size_t turn=0;while(done<samples&&!bad){size_t ask=std::min<uint64_t>(choices[turn++%5],samples-done);for(size_t j=0;j<ask;j++){pattern(v.data()+j*bytes,done+j);times[done+j]=C::now();}size_t n=ask==1?q.push(v.data()):q.pushn(v.data(),ask);if(n==0){x.fail_push++;std::this_thread::yield();continue;}if(n<ask)x.fail_push++;done+=n;depth.fetch_add((int)n,std::memory_order_relaxed);}});std::thread c([&]{pin("MRING_BENCH_CONSUMER_CPU");std::vector<unsigned char>v(64*bytes);uint64_t done=0;size_t turn=0;while(done<samples&&!bad){size_t ask=std::min<uint64_t>(choices[turn++%5],samples-done);size_t n=ask==1?(q.pop(v.data())?1:0):q.popn(v.data(),ask);if(n==0){x.fail_pop++;std::this_thread::yield();continue;}if(n<ask)x.fail_pop++;auto now=C::now();for(size_t j=0;j<n;j++){if(!check(v.data()+j*bytes,done+j)){bad=true;break;}x.lat.push_back(std::chrono::duration<double,std::nano>(now-times[done+j]).count());}done+=n;x.ok+=n;int d=depth.fetch_sub((int)n,std::memory_order_relaxed)-(int)n;x.occ.push_back(std::max(0,std::min(int(cap),d)));}});p.join();c.join();if(bad)return 2;report(q,x,std::chrono::duration_cast<std::chrono::nanoseconds>(C::now()-start).count());return 0;}
int main(int argc,char**argv){if(argc<7)return 64;impl=argv[1];workload=argv[2];cap=strtoul(argv[3],0,10);bytes=strtoul(argv[4],0,10);batch=strtoul(argv[5],0,10);samples=strtoull(argv[6],0,10);double rate=argc>7?strtod(argv[7],0):100000.0;if(!cap||!bytes||!batch||!samples||cap&(cap-1))return 64;
#if MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SINGLE_CONTEXT
if((impl=="ring"||impl=="zero-copy")&&(workload=="pingpong"||workload=="saturated"||workload=="paced"||workload=="bursty"||workload=="near_empty"||workload=="near_full"||workload=="backpressure"||workload=="mixed"))return 66;
#endif
Queue*q=make();if(!q)return 65;Stats x;auto start=C::now();int rc=0;if(workload=="single")rc=single(*q,x);else if(workload=="saturated")rc=saturated(*q,x);else if(workload=="pingpong"){Queue*r=make();if(!r)return 65;rc=pingpong(*q,*r,x);delete r;}else if(workload=="paced")rc=paced(*q,x,rate);else if(workload=="bursty")rc=paced(*q,x,rate,batch,50);else if(workload=="near_empty")rc=paced(*q,x,rate);else if(workload=="near_full")rc=controlled(*q,x,90U);else if(workload=="controlled")rc=controlled(*q,x,argc>8?unsigned(strtoul(argv[8],0,10)):50U);else if(workload=="backpressure")rc=backpressure(*q,x);else if(workload=="mixed")rc=mixed(*q,x);else {fprintf(stderr,"unknown workload: %s\n",workload.c_str());rc=65;}if(!rc && workload=="single")report(*q,x,std::chrono::duration_cast<std::chrono::nanoseconds>(C::now()-start).count());delete q;return rc;}
