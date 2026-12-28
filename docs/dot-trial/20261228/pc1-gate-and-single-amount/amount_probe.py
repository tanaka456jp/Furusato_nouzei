from decimal import Decimal
from collections import Counter
import re
counts=Counter()
# Python binary64 is a model of the CDbl value after parsing a decimal;
# actual Windows VBA locale/IsNumeric and Excel execution are NOT_RUN.
for i in (0,1,99,999999,8800000,999999999999,1000000000000):
 for suffix in ('.0000000000000000001','.00000000000000001','.000000000001','.000001','.5'):
  s=str(i)+suffix
  f=float(s)
  old=0 <= f <=10**12 and f==int(f)
  new=bool(re.fullmatch(r'[0-9]{1,13}',s) and int(s)<=10**12)
  assert not new and Decimal(s)!=int(Decimal(s))
  counts['old_false_integer' if old else 'old_rejected']+=1
for n in (0,1,100,999999999999,1000000000000,1000000000001):
 s=str(n); expected=n<=10**12
 assert (bool(re.fullmatch(r'[0-9]{1,13}',s) and int(s)<=10**12))==expected
 counts['literal_control']+=1
print(dict(counts))
