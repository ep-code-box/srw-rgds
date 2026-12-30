#include "dirty_regions.h"
#include <array>
#include <cassert>
#include <cstdio>
#include <random>
int main() {
    std::mt19937 rng(73270);
    std::vector<srwz::Rect> regions;
    for (int trial=0; trial<20000; ++trial) {
        int pw=64 << (rng()%2), ph=(pw==64?32:64) << (rng()%2);
        unsigned bp=rng()%16384, bw=rng()%32;
        int w=1+rng()%1024, h=1+rng()%1024;
        std::array<bool,512> changed{};
        for (auto&& flag:changed) flag=(rng()%7==0);
        srwz::dirtyRegions(regions,w,h,pw,ph,bp,bw,[&](unsigned p){return changed.at(p);});
        int area=0;
        for (const auto& r:regions) {
            assert(r.x>=0 && r.y>=0 && r.w>0 && r.h>0 && r.x+r.w<=w && r.y+r.h<=h);
            area+=r.w*r.h;
        }
        for (int y=0;y<h;y+=ph) for(int x=0;x<w;x+=pw) {
            unsigned base=bp+32*((y/ph)*(bw*64/pw)+x/pw);
            bool expected=false;
            for (unsigned block=base;block<base+32;block++)
                expected |= changed[(block/32)%512];
            int hits=0;
            for (auto r:regions)
                hits+=r.x<=x && r.y<=y && r.x+r.w>=std::min(w,x+pw) && r.y+r.h>=std::min(h,y+ph);
            assert(hits==int(expected));
            if (expected) area-=std::min(pw,w-x)*std::min(ph,h-y);
        }
        assert(area==0);
    }
    std::puts("PASS 20000 dirty-region layouts");
}
