# DBLP Strongly Interpretable Case Study

- Source: one-pass beam mining on local DBLP graph
- Acceptance rule: topic words must appear in paper title or venue
- Candidate paths checked: `500`
- Accepted paths: `1`
- Rejected non-overlapping candidates before success: `59`
- Layer counts: `{0: 1, 1: 1, 2: 1, 3: 1}`
- Nodes: `4`
- Edges: `3`

## Accepted paths

### Path 1
- Score: `34.3806`
- Local path: `[(0, 7034), (1, 588382), (2, 5559252), (3, 49760)]`
- Topic: `optimization problem`
- Author: `Dennis Ommen`
- Paper: `Structured Contact Force Optimization for Kino-Dynamic Motion Generation` (`64e980f03fda6d7f069e6d9d`)
- Venue: `Conference on Multimedia Modeling (MMM)`
- Why accepted: topic words ['optimization'] appear in paper title

## Edges
- `(0, 7034, 588382)`
- `(1, 588382, 5559252)`
- `(2, 5559252, 49760)`

## Rejected examples
- score `38.4843`, path `[(0, 7034), (1, 588382), (2, 1478699), (3, 46579)]`: topic 'optimization problem' not supported by title/venue; title=`Motion Segmentation of 3D Video Using Modified Shape Distribution`, venue=`CogRobKR`
- score `37.9078`, path `[(0, 7034), (1, 588382), (2, 2227852), (3, 152458)]`: topic 'optimization problem' not supported by title/venue; title=`Quantum Set Theory Extending the Standard Probabilistic Interpretation of Quantum Theory`, venue=`dgo '17 Proceedings of the 18th Annual International Conference on Digital Government Research`
- score `37.0136`, path `[(0, 7034), (1, 588382), (2, 4141840), (3, 73260)]`: topic 'optimization problem' not supported by title/venue; title=`Localization and Tracking for AUVs in Marine Information Networks: Research Directions, Recent Advances, and Challenges`, venue=`IEEE Comp. Int. Mag.`
- score `36.9762`, path `[(0, 7034), (1, 588382), (2, 2970871), (3, 152573)]`: topic 'optimization problem' not supported by title/venue; title=`Multiobject Tracking for Generic Observation Model Using Labeled Random Finite Sets`, venue=`emnlp 2022`
- score `36.4822`, path `[(0, 7034), (1, 588382), (2, 2725288), (3, 106931)]`: topic 'optimization problem' not supported by title/venue; title=`Reconstruction of Multiple Descriptions by MMSE Estimation`, venue=`Nuclear Medicine Communications`
- score `36.1520`, path `[(0, 7034), (1, 588382), (2, 4224564), (3, 60009)]`: topic 'optimization problem' not supported by title/venue; title=`Machine Learning Based Method for the Evaluation of the Analgesia Nociception Index in the Assessment of General Anesthesia`, venue=`European University Information Systems`
- score `36.1440`, path `[(0, 7034), (1, 588382), (2, 2810241), (3, 73716)]`: topic 'optimization problem' not supported by title/venue; title=`Structurally Cyclic Petri Nets`, venue=`IEEE International Conference on Healthcare Informatics IEEE International Conference on Healthcare Informatics`
- score `36.0906`, path `[(0, 7034), (1, 588382), (2, 3479145), (3, 106591)]`: topic 'optimization problem' not supported by title/venue; title=`Target Detection by Exploiting Superpixel-Level Statistical Dissimilarity for SAR Imagery`, venue=`New Technologies and Developments in Unmanned Systems Sustainable Aviation`
- score `35.7889`, path `[(0, 7034), (1, 588382), (2, 3765102), (3, 47568)]`: topic 'optimization problem' not supported by title/venue; title=`From High-Level Modeling Toward Efficient and Trustworthy Circuits.`, venue=`CompEd (Working Group Reports)`
- score `35.6835`, path `[(0, 7034), (1, 588382), (2, 2684999), (3, 125018)]`: topic 'optimization problem' not supported by title/venue; title=`Performance Comparison of Coded OFDM with DFT-Precoding over Nonlinear Channels`, venue=`Proceedings of the ACM Symposium on User Interface Software and Technology ACM Symposium on User Interface Software and `
- score `35.6009`, path `[(0, 7034), (1, 588382), (2, 1524979), (3, 39237)]`: topic 'optimization problem' not supported by title/venue; title=`Committed-Choice Concurrent Logic Programming in Linear Logic.`, venue=`Biological and Artificial Computation From Neuroscience to Technology Lecture Notes in Computer Science`
- score `35.5447`, path `[(0, 7034), (1, 588382), (2, 3229398), (3, 115115)]`: topic 'optimization problem' not supported by title/venue; title=`Boris (Boaz) Trakhtenbrot, 1921-2016.`, venue=`PerMIn'12 Proceedings of the First Indo-Japan conference on Perception and Machine Intelligence`
- score `35.5292`, path `[(0, 7034), (1, 588382), (2, 2231231), (3, 106512)]`: topic 'optimization problem' not supported by title/venue; title=`Recommender Systems using Pennant Diagrams in Digital Libraries.`, venue=`New Digital Signal Processing Methods`
- score `35.5162`, path `[(0, 7034), (1, 588382), (2, 1228971), (3, 117121)]`: topic 'optimization problem' not supported by title/venue; title=`Analysing the Corporate Responsibility Web Pages of Consumer Electronics Companies: Implications for Process Improvement`, venue=`Proceedings of the ... IEEE International Conference on Virtual Environments, Human-Computer Interfaces and Measurement `
- score `35.3431`, path `[(0, 7034), (1, 530017), (2, 3662188), (3, 98567)]`: topic 'optimization problem' not supported by title/venue; title=`A Deep Generative Model for Semi-Supervised Classification with Noisy Labels`, venue=`Life`
- score `35.3097`, path `[(0, 7034), (1, 588382), (2, 2457194), (3, 125982)]`: topic 'optimization problem' not supported by title/venue; title=`Integrating Global Position Estimation and Position Tracking for Mobile Robots: the Dynamic Markov Localization Approach`, venue=`Proceedings of the IFIP TC6/WG6.1 Twelth International Symposium on Protocol Specification, Testing and Verification XII`
- score `35.3038`, path `[(0, 7034), (1, 588382), (2, 2849903), (3, 85620)]`: topic 'optimization problem' not supported by title/venue; title=`On the Transport Capacity of Next-Generation Cellular Networks with Vehicular D2D Underlay.`, venue=`International Conference on Modeling, Simulation & Visualization Methods`
- score `35.2482`, path `[(0, 7034), (1, 588382), (2, 2967983), (3, 74889)]`: topic 'optimization problem' not supported by title/venue; title=`Word Representation Models for Morphologically Rich Languages in Neural Machine Translation.`, venue=`IEEE Vehicular Technology Conference`
- score `35.2088`, path `[(0, 7034), (1, 588382), (2, 2189022), (3, 106523)]`: topic 'optimization problem' not supported by title/venue; title=`Losing Images in Digital Radiology: More Than You Think`, venue=`New England Journal of Medicine`
- score `35.2003`, path `[(0, 7034), (1, 569979), (2, 3149040), (3, 139019)]`: topic 'optimization problem' not supported by title/venue; title=`Time-Dependent Behavior of Microvascular Blood Flow and Oxygenation: A Predictor of Functional Outcomes`, venue=`Seventh International Conference on Networking (icn 2008)`