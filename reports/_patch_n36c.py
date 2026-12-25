# N36 round11 补丁 C：修复 N30 回归抓到的残留引用
#   __n31.roadLabelGeneric() 仍调用 N36 已移除的 roadLabelGenericMode() → 调用即抛 ReferenceError
import io

P = 'shared/app.js'
s = io.open(P, encoding='utf-8', newline='').read()

old = "      roadLabelGeneric: () => roadLabelGenericMode(),\n"
new = ("      // N36：省级已改口径（原 roadLabelGenericMode 已移除）——给探针的新口径\n"
       "      roadLabelGeneric: () => false,\n"
       "      roadLabelsHiddenInProvince: () => roadLabelsHiddenInProvinceView(),\n")
n = s.count(old)
assert n == 1, 'anchor count=%d' % n
s = s.replace(old, new)
io.open(P, 'w', encoding='utf-8', newline='').write(s)
print('OK %s 1 edit' % P)
