"""Odds that the next test of the frozen earnings rule clears zero, from the 2023-24 week-clustered interval [-13.6, +287.3] on n 565. Normal approximation; assumes new trades are as noisy as 2023-24."""
from statistics import NormalDist
P=NormalDist().cdf;s=(287.3+13.6)/2/1.96;n0=565;m0=134.5
def se(n):return s*(n0/n)**.5
for nm,n in(("2026 alone",406),("2026 + 2015-19 at 150 a year",406+750)):
    for mu in(0,70,134.5):print(nm,"n",n,"true edge",mu,"needs mean > %.0f"%(1.96*se(n)),"chance to pass %.0f%%"%(100*(1-P((1.96*se(n)-mu)/se(n)))))
n=406;need=(1.96*se(n0+n)*(n0+n)-m0*n0)/n
for mu in(0,70,134.5):print("2026 pooled with 2023-24, true edge",mu,"needs 2026 mean > %.0f"%need,"chance to pass %.0f%%"%(100*(1-P((need-mu)/se(n)))))
