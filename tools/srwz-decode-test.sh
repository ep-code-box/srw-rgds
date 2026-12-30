#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/../SRWZ-native/local/rgds-tuned"
g=runtime/src/lib/gs/gs_gpu_backend.cpp
{
cat <<'CPP'
#include "runtime/gs/ps2_gs_memory.h"
#include "runtime/gs/gs_types.h"
#include <chrono>
#include <random>
#include <cstdio>
#include <cassert>
using ReadFn = decltype(&GSMem::ReadCT32);
CPP
sed -n '/^    uint32_t applyTexa(/,/^    }$/p; /^    struct DecodeJob$/,/^    static void decodeRows(/{ /static void decodeRows(/!p; }' "$g"
cat <<'CPP'
template<GSMem::PixelStorageMode M,class Table>
void check(ReadFn read,const Table& lut,uint8_t* ram){
 std::mt19937 rng(123);
 std::vector<uint8_t> idx(640*512);
 std::vector<uint32_t> col(640*512);
 constexpr bool indexed=M==GSMem::P8 || M==GSMem::P4;
 std::vector<uint8_t> oldIdx(idx.size());
 std::vector<uint32_t> oldCol(col.size());
 double slow=0, fast=0;
 for(int n=0;n<200;n++){
  int w=1+rng()%640, h=1+rng()%512;
  DecodeJob j{ram,read,unsigned(rng()%16384),unsigned(rng()%32),uint8_t(M),w,{uint8_t(rng()),bool(n%2),0},idx.data(),col.data(),int(rng()%512),int(rng()%512)};
  auto t=std::chrono::steady_clock::now();
  decodePageRows<M>(j,0,h-1,lut);
  auto t1=std::chrono::steady_clock::now();
  for(int y=0;y<h;y++)for(int x=0;x<w;x++){
   uint32_t expected=read(ram,j.tbp0,j.tbw,x+j.x,y+j.y);
   if constexpr(!indexed) expected=applyTexa(j.texa,j.psm,expected);
   if constexpr(indexed) oldIdx[y*w+x]=expected;
   else oldCol[y*w+x]=expected;
  }
  fast+=std::chrono::duration<double>(t1-t).count();
  slow+=std::chrono::duration<double>(std::chrono::steady_clock::now()-t1).count();
  assert(indexed ? !std::memcmp(oldIdx.data(),idx.data(),w*h)
                 : !std::memcmp(oldCol.data(),col.data(),w*h*4));
 }
 printf("PSM %x PASS 200 layouts new=%.2f ms reference=%.2f ms\n",unsigned(M),fast*1000,slow*1000);
}
int main(){
 using namespace GSMem;
 InitLookupTables();
 std::vector<uint8_t> ram(MEMORY_SIZE);
 std::mt19937 rng(777);
 for(auto &v:ram)v=rng();
 check<P4>(ReadP4,PageTableP4,ram.data());
 check<P8>(ReadP8,PageTableP8,ram.data());
 check<C24>(ReadCT24,PageTableC32,ram.data());
 check<C32>(ReadCT32,PageTableC32,ram.data());
}
CPP
} > decode_test.cpp
clang++ -std=c++20 -O2 -Iruntime/include decode_test.cpp runtime/src/lib/gs/ps2_gs_memory.cpp -o decode_test
./decode_test
