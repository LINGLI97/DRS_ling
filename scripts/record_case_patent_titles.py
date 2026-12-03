"""Bibliographic titles verified from Google Patents records on 2026-12-03."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
FOLDER=ROOT/'build/case-studies/milp-paper-cases-20261203/Patents_search/case_002/Patents'
titles={
'3522346':('Nonthrombogenic microcapsules','Blood-compatible microcapsules'),
'3725113':('Blood compatible microencapsulated detoxicants and method for making','Detoxicant microcapsules'),
'4118336':('Novel cellulose microcapsules and preparation thereof','Cellulose microcapsules'),
'4123381':('Process for producing cellulose microcapsules, and resulting cellulose microcapsules','Cellulose capsule production'),
'4169804':('Magnetically responsive composite microparticle','Magnetic microparticles'),
'4218321':('Device for removal of excess water from blood','Blood-water removal'),
'4352883':('Encapsulation of biological material','Biological-material encapsulation'),
'4353888':('Encapsulation of live animal cells','Live-cell encapsulation'),
'4391909':('Microcapsules containing viable tissue cells','Viable-cell microcapsules'),
'4407957':('Reversible microencapsulation of a core material','Reversible microencapsulation'),
'4537860':('Static cell culture maintenance system','Static cell culture'),
'4559304':('Substratum for cell culture and a method for culturing and isolating cells using same','Cell-culture substrate'),
'4640895':('Biphasic media culture apparatus','Biphasic cell culture'),
'4647536':('Method of encapsulating biomaterial in bead polymers','Biomaterial in polymer beads'),
'4649117':('Air lift bioreactor','Air-lift bioreactor'),
'4649118':('Cell culturing apparatus with improved stirring and filter means','Stirred cell-culture apparatus'),
'4675002':('Liver assist device employing transformed cell lines','Cell-based liver assist'),
'4692411':('Separation of specific biological cells by a biochemical filter','Biochemical cell filter'),
'4703108':('Biodegradable matrix and methods for producing same','Biodegradable matrix'),
'4743545':('Hollow porous microspheres containing biocatalyst','Biocatalyst microspheres'),
'4923598':('Apparatus for the treatment of blood in particular for hemodialysis and hemofiltration','Blood-treatment apparatus'),
'5496728':('Encapsulation of liquids in micro-organisms','Liquids in microorganisms'),
'5529914':('Gels for encapsulation of biological materials','Biological-material gels'),
'5560909':('Insecticidal compositions and process for preparation thereof','Insecticidal compositions'),
'5573934':('Gels for encapsulation of biological materials','Biological-material gels'),
'5605835':('Bioreactor device with application as a bioartificial liver','Bioartificial liver'),
'5643569':('Preparation of agarose coated, solid agarose-collagen beads containing secretory cells','Secretory-cell beads'),
'5801033':('Gels for encapsulation of biological materials','Biological-material gels'),
'5843743':('Gels for encapsulation of biological materials','Biological-material gels'),
'5871985':('Particulate non cross-linked chitosan core matrices for encapsulated cells','Chitosan cell matrices'),
'5965070':('Fractionated agaroid compositions, their preparation, and use','Fractionated agaroid compositions')}
records={p:dict(title=title,label=label,url=f'https://patents.google.com/patent/US{p}',
               verified_on='2026-12-03',label_is_abbreviated=True) for p,(title,label) in titles.items()}
(FOLDER/'semantic_labels.json').write_text(json.dumps(records,indent=2)+'\n')
(FOLDER/'title_fetch_status.json').write_text(json.dumps(dict(expected=31,retrieved=31,failed={},
    method='Verified through web access to patent records; direct server HTTP fetch was unavailable'),indent=2)+'\n')
