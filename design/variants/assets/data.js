window.FOLIO = {
 "project": "Fixture plate",
 "revisions": [
  {
   "label": "A",
   "name": "Fixture-A.pdf",
   "created": "2026-12-24 05:58:18"
  },
  {
   "label": "B",
   "name": "Fixture-B.pdf",
   "created": "2026-12-24 05:58:18"
  }
 ],
 "sheets": [
  {
   "id": 1,
   "revision": 1,
   "page": 1,
   "file": "Fixture-A.pdf",
   "state": "done"
  },
  {
   "id": 2,
   "revision": 1,
   "page": 2,
   "file": "Fixture-A.pdf",
   "state": "done"
  },
  {
   "id": 3,
   "revision": 2,
   "page": 1,
   "file": "Fixture-B.pdf",
   "state": "done"
  },
  {
   "id": 4,
   "revision": 2,
   "page": 2,
   "file": "Fixture-B.pdf",
   "state": "done"
  }
 ],
 "pair": {
  "a": 1,
  "b": 4,
  "basis": "sheet number"
 },
 "summary": {
  "Removed": 1,
  "Moved": 1,
  "Added": 2,
  "Changed": 11
 },
 "changes": [
  {
   "n": 1,
   "group": "geometry",
   "type": "Removed",
   "a": [
    0.2738888888888889,
    0.36519607843137253,
    0.33055555555555555,
    0.4673202614379085
   ],
   "b": null
  },
  {
   "n": 2,
   "group": "geometry",
   "type": "Moved",
   "a": [
    0.5888888888888889,
    0.37336601307189543,
    0.6327777777777778,
    0.4591503267973856
   ],
   "b": [
    0.6355555653572083,
    0.37336599826812744,
    0.6777777671813965,
    0.4591503143310547
   ]
  },
  {
   "n": 3,
   "group": "geometry",
   "type": "Added",
   "a": null,
   "b": [
    0.4738888740539551,
    0.22467319667339325,
    0.5183333158493042,
    0.29003268480300903
   ]
  },
  {
   "n": 4,
   "group": "geometry",
   "type": "Added",
   "a": null,
   "b": [
    0.4738888740539551,
    0.5490196347236633,
    0.5183333158493042,
    0.6192810535430908
   ]
  },
  {
   "n": 5,
   "group": "record",
   "type": "Changed",
   "kind": "callout",
   "field": "text",
   "old": "Ø12 ±0.10",
   "new": "Ø12 ±0.05",
   "a": [
    0.334,
    0.2660000071806066,
    0.40916796875,
    0.29840000376981846
   ],
   "b": [
    0.334,
    0.2660000071806066,
    0.40916796875,
    0.29840000376981846
   ]
  },
  {
   "n": 6,
   "group": "record",
   "type": "Changed",
   "kind": "title",
   "field": "revision",
   "old": "A",
   "new": "B",
   "a": [
    0.792,
    0.7662132711971508,
    0.8577410888671875,
    0.7924809175379136
   ],
   "b": [
    0.792,
    0.7662132711971508,
    0.8577410888671875,
    0.7924809175379136
   ]
  },
  {
   "n": 7,
   "group": "record",
   "type": "Changed",
   "kind": "bom",
   "field": "material",
   "old": "Aluminum",
   "new": "Steel",
   "a": [
    0.035,
    0.8000368006089155,
    0.46478497314453127,
    0.8263044469496783
   ],
   "b": [
    0.035,
    0.8000368006089155,
    0.4366269836425781,
    0.8263044469496783
   ]
  },
  {
   "n": 8,
   "group": "record",
   "type": "Changed",
   "kind": "title",
   "field": "material",
   "old": "Aluminum",
   "new": "Steel",
   "a": [
    0.608,
    0.8191544476677389,
    0.7192410888671875,
    0.8454220940085019
   ],
   "b": [
    0.608,
    0.8191544476677389,
    0.6910831298828125,
    0.8454220940085019
   ]
  },
  {
   "n": 9,
   "group": "record",
   "type": "Changed",
   "kind": "bom",
   "field": "qty",
   "old": "4",
   "new": "6",
   "a": [
    0.035,
    0.844154447667739,
    0.44168399047851564,
    0.8704220940085018
   ],
   "b": [
    0.035,
    0.844154447667739,
    0.44168399047851564,
    0.8704220940085018
   ]
  },
  {
   "n": 10,
   "group": "record",
   "type": "Changed",
   "kind": "title",
   "field": "date",
   "old": "2026-05-02",
   "new": "2026-05-12",
   "a": [
    0.608,
    0.9250368006089155,
    0.709166259765625,
    0.9513044469496783
   ],
   "b": [
    0.608,
    0.9250368006089155,
    0.709166259765625,
    0.9513044469496783
   ]
  }
 ],
 "bomA": [
  {
   "id": 9,
   "fields": {
    "qty": "1",
    "item": "1",
    "name": "Fixture plate",
    "material": "Aluminum"
   },
   "box": [
    0.035,
    0.8000368006089155,
    0.46478497314453127,
    0.8263044469496783
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  },
  {
   "id": 12,
   "fields": {
    "qty": "4",
    "item": "2",
    "name": "Socket cap screw",
    "material": "A2-70"
   },
   "box": [
    0.035,
    0.844154447667739,
    0.44168399047851564,
    0.8704220940085018
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  },
  {
   "id": 15,
   "fields": {
    "qty": "1",
    "item": "3",
    "name": "Locator assembly",
    "material": "Mixed"
   },
   "box": [
    0.035,
    0.8882720947265625,
    0.44167098999023435,
    0.9145397410673254
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  },
  {
   "id": 16,
   "fields": {
    "qty": "1",
    "item": "3.1",
    "name": "Dowel pin",
    "material": "Hardened steel"
   },
   "box": [
    0.035,
    0.932389741785386,
    0.49515298461914065,
    0.9586573881261489
   ],
   "method": "Vector",
   "parent": 15,
   "detail": null,
   "flag": 0
  }
 ],
 "bomB": [
  {
   "id": 54,
   "fields": {
    "qty": "1",
    "item": "1",
    "name": "Fixture plate",
    "material": "Steel"
   },
   "box": [
    0.035,
    0.8000368006089155,
    0.4366269836425781,
    0.8263044469496783
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  },
  {
   "id": 57,
   "fields": {
    "qty": "6",
    "item": "2",
    "name": "Socket cap screw",
    "material": "A2-70"
   },
   "box": [
    0.035,
    0.844154447667739,
    0.44168399047851564,
    0.8704220940085018
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  },
  {
   "id": 60,
   "fields": {
    "qty": "1",
    "item": "3",
    "name": "Locator assembly",
    "material": "Mixed"
   },
   "box": [
    0.035,
    0.8882720947265625,
    0.44167098999023435,
    0.9145397410673254
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  },
  {
   "id": 61,
   "fields": {
    "qty": "1",
    "item": "3.1",
    "name": "Dowel pin",
    "material": "Hardened steel"
   },
   "box": [
    0.035,
    0.932389741785386,
    0.49515298461914065,
    0.9586573881261489
   ],
   "method": "Vector",
   "parent": 60,
   "detail": null,
   "flag": 0
  }
 ],
 "titleA": [
  {
   "id": 1,
   "fields": {
    "sheet": "01"
   },
   "box": [
    0.856,
    0.050029412437887756,
    0.9182440185546875,
    0.07837941225837258
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  },
  {
   "id": 7,
   "fields": {
    "part": "FP-120"
   },
   "box": [
    0.608,
    0.7662132711971508,
    0.7293812255859375,
    0.7924809175379136
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  },
  {
   "id": 8,
   "fields": {
    "revision": "A"
   },
   "box": [
    0.792,
    0.7662132711971508,
    0.8577410888671875,
    0.7924809175379136
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  },
  {
   "id": 10,
   "fields": {
    "material": "Aluminum"
   },
   "box": [
    0.608,
    0.8191544476677389,
    0.7192410888671875,
    0.8454220940085019
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  },
  {
   "id": 11,
   "fields": {
    "scale": "NTS"
   },
   "box": [
    0.792,
    0.8191544476677389,
    0.8577410888671875,
    0.8454220940085019
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  },
  {
   "id": 13,
   "fields": {
    "units": "mm"
   },
   "box": [
    0.608,
    0.8720956241383272,
    0.6665,
    0.89836327047909
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  },
  {
   "id": 14,
   "fields": {
    "author": "M. Rao"
   },
   "box": [
    0.792,
    0.8720956241383272,
    0.8794251708984375,
    0.89836327047909
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  },
  {
   "id": 17,
   "fields": {
    "date": "2026-05-02"
   },
   "box": [
    0.608,
    0.9250368006089155,
    0.709166259765625,
    0.9513044469496783
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  }
 ],
 "titleB": [
  {
   "id": 46,
   "fields": {
    "sheet": "01"
   },
   "box": [
    0.856,
    0.050029412437887756,
    0.9182440185546875,
    0.07837941225837258
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  },
  {
   "id": 52,
   "fields": {
    "part": "FP-120"
   },
   "box": [
    0.608,
    0.7662132711971508,
    0.7293812255859375,
    0.7924809175379136
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  },
  {
   "id": 53,
   "fields": {
    "revision": "B"
   },
   "box": [
    0.792,
    0.7662132711971508,
    0.8577410888671875,
    0.7924809175379136
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  },
  {
   "id": 55,
   "fields": {
    "material": "Steel"
   },
   "box": [
    0.608,
    0.8191544476677389,
    0.6910831298828125,
    0.8454220940085019
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  },
  {
   "id": 56,
   "fields": {
    "scale": "NTS"
   },
   "box": [
    0.792,
    0.8191544476677389,
    0.8577410888671875,
    0.8454220940085019
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  },
  {
   "id": 58,
   "fields": {
    "units": "mm"
   },
   "box": [
    0.608,
    0.8720956241383272,
    0.6665,
    0.89836327047909
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  },
  {
   "id": 59,
   "fields": {
    "author": "M. Rao"
   },
   "box": [
    0.792,
    0.8720956241383272,
    0.8794251708984375,
    0.89836327047909
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  },
  {
   "id": 62,
   "fields": {
    "date": "2026-05-12"
   },
   "box": [
    0.608,
    0.9250368006089155,
    0.709166259765625,
    0.9513044469496783
   ],
   "method": "Vector",
   "parent": null,
   "detail": null,
   "flag": 0
  }
 ],
 "calloutsB": [
  {
   "id": 47,
   "fields": {
    "text": "2"
   },
   "box": [
    0.889,
    0.13385293623980354,
    0.8967839965820312,
    0.16220294727998621
   ],
   "method": "Vector",
   "parent": null,
   "detail": {
    "type": "balloon",
    "unit": null,
    "lower": null,
    "upper": null,
    "symbol": null,
    "nominal": 2
   },
   "flag": 0
  },
  {
   "id": 48,
   "fields": {
    "text": "Ø12 ±0.05"
   },
   "box": [
    0.334,
    0.2660000071806066,
    0.40916796875,
    0.29840000376981846
   ],
   "method": "Vector",
   "parent": null,
   "detail": {
    "type": "tolerance",
    "unit": null,
    "lower": -0.05,
    "upper": 0.05,
    "symbol": "Ø",
    "nominal": 12
   },
   "flag": 0
  },
  {
   "id": 49,
   "fields": {
    "text": "60"
   },
   "box": [
    0.09794999694824219,
    0.4065176571116728,
    0.11718599700927734,
    0.4294117647058823
   ],
   "method": "Vector",
   "parent": null,
   "detail": {
    "type": "dimension",
    "unit": null,
    "lower": null,
    "upper": null,
    "symbol": null,
    "nominal": 60
   },
   "flag": 0
  },
  {
   "id": 50,
   "fields": {
    "text": "NOTE: Deburr"
   },
   "box": [
    0.853,
    0.5766176560345818,
    0.929679931640625,
    0.6008647245519302
   ],
   "method": "Vector",
   "parent": null,
   "detail": {
    "type": "note",
    "unit": null,
    "lower": null,
    "upper": null,
    "symbol": null,
    "nominal": null
   },
   "flag": 0
  },
  {
   "id": 51,
   "fields": {
    "text": "120"
   },
   "box": [
    0.487,
    0.6822794297162225,
    0.5103519897460937,
    0.7105676538803998
   ],
   "method": "Vector",
   "parent": null,
   "detail": {
    "type": "dimension",
    "unit": null,
    "lower": null,
    "upper": null,
    "symbol": null,
    "nominal": 120
   },
   "flag": 0
  }
 ],
 "history": [
  {
   "at": "2026-12-24 09:41",
   "reviewer": "R. Mehta",
   "reason": "Print shows 6 at the bolt circle",
   "field": "qty",
   "old": "4",
   "new": "6",
   "record": "Socket cap screw"
  }
 ]
};
