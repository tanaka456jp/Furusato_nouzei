from review import *
def main():
 with tempfile.TemporaryDirectory(dir=P) as s:
  w=Path(s);p=w/'bracket.pdf';pdf(p);rs=all_page_rows(p,2026)
  # Sole source accepted line (original G04 6.8m; G05 5.02m; G46 670k). Paper remains unchanged.
  r=rs[0]; print('ORIGINAL',r['R_SOURCE_YEAR'],r['R_SOURCE_BASIC'],r['STATUS'],r['REASON'],r['REFERENCE_LIMIT'],r['EDIT_WARNINGS'])
  for key,gross,inc,year in [('low',6500000,4760000,2026),('R7',6500000,4760000,2025),('restored',6800000,5020000,2026)]:
   r=round_(w,[r],key,lambda i:dict(EDIT_SOURCE_YEAR=year,EDIT_SALARY_GROSS=gross,EDIT_SALARY_REFERENCE=inc))[0]
   print(key, r['R_SOURCE_YEAR'],r['R_SOURCE_BASIC'],r['STATUS'],r['REASON'],r['REFERENCE_LIMIT'],r['EDIT_WARNINGS'],r['TOTAL_DEDUCTIONS'])
if __name__=='__main__':main()
