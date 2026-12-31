"""Compact contiguous runs of identical function slots, preserving every hole."""
import re
from pathlib import Path
def compact(path):
    original=path.read_text()
    if 'struct SlotRange' in original: return
    start=original.index('        g_ps2RecompiledFunctionTable[')
    end=original.index('\n    }',start)
    table=original[start:end].splitlines()
    runs=[]
    for line in table:
        match=re.fullmatch(r'\s*g_ps2RecompiledFunctionTable\[(\d+)\] = (\w+); // 0x[\da-fA-F]+',line)
        if not match: raise ValueError(line)
        i,fn=int(match[1]),match[2]
        if runs and runs[-1][1]==i and runs[-1][2]==fn: runs[-1][1]+=1
        else: runs.append([i,i+1,fn])
    assert sum(b-a for a,b,_ in runs)==len(table)
    body="""        struct SlotRange { uint32_t first, last; PS2Runtime::RecompiledFunction fn; };
        static const SlotRange ranges[] = {
""" + ''.join(f'            {{{a}, {b}, {fn}}},\n' for a,b,fn in runs) + """        };
        for (const auto& r : ranges)
            for (uint32_t i=r.first; i<r.last; ++i)
                g_ps2RecompiledFunctionTable[i] = r.fn;"""
    path.write_text(original[:start]+body+original[end:])
    print(len(table),'slots in',len(runs),'ranges')
if __name__=='__main__':
    compact(Path(__file__).resolve().parents[1]/'local/best-kr/output/register_functions.cpp')
