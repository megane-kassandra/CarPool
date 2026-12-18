# Modèles de comparaison faciale

À la première comparaison, `face_engine.py` télécharge les modèles vérifiés par SHA-256 dans ce dossier. Les fichiers `.onnx` sont ignorés par Git.

- **YuNet** (`face_detection_yunet_2023mar.onnx`) : détection et points de repère, licence MIT. [Source et licence](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet).
- **SFace INT8** (`face_recognition_sface_2021dec_int8.onnx`) : alignement et vecteur facial de comparaison, licence Apache 2.0. [Source, variantes quantifiées et licence](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface).

Le seuil cosine par défaut suit le seuil de référence SFace d’OpenCV (0,363). Les images sont traitées par le User Service et ne sont pas envoyées à AWS ou à un autre service de comparaison cloud.
