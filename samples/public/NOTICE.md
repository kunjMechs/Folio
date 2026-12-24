# Public floor plan sample

| File | Origin |
| --- | --- |
| FloorPlanCAD-0000-0009-A.png | Unmodified sample `data/0000-0009.png` from [FloorPlanCAD on Hugging Face](https://huggingface.co/datasets/Voxel51/FloorPlanCAD), SHA-256 `32003a1be678207239376d6b70479f2df97df67762e938641865f89dc2132545` |
| FloorPlanCAD-0000-0009-B.png | Derived from A by `tools/public_sample.py` using the edit log in `expected.json` |

**Authors.** Zhiwen Fan, Lingjie Zhu, Honghua Li, Xiaohao Chen, Siyu Zhu and Ping Tan. *FloorPlanCAD: A Large-Scale CAD Drawing Dataset for Panoptic Symbol Spotting*, ICCV 2021.

**License.** The dataset card carries two labels. Its metadata says CC BY-SA 4.0 and its description says CC BY-NC 4.0. These two files are shared for non-commercial evaluation with attribution, and revision B is offered under the same terms as A. Remove this folder before any commercial use.

**Edits in B.** One stair tread erased, one round floor symbol relocated and one rectangle added. Pixel boxes are in `expected.json`. The labels were written from the image before the comparison ran and were unchanged afterwards.

The sample has no title block or parts list. It checks visual comparison only.
