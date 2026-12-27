# Parking-space training

Use the existing SmartPark parking pipeline with YOLO11 instance segmentation and a separate YOLO11 two-class classifier. The segmenter learns one parking_space class from bay polygons. The classifier learns available and occupied from labeled crops. The backend returns uncertain when confidence or temporal evidence is insufficient.

## Data access

The [official MetaPKLot repository](https://github.com/DSBD-Research/MetaPKLot-Dataset) provides COCO-style parking-spot polygons and occupancy labels. PKLot is listed as CC BY 4.0 and CNRPark-EXT as ODbL 1.0. Review the original terms and attribution requirements. PLds images must be requested separately.

The Colab notebook supports existing extracted files or an explicitly enabled selective download. A full checkout can be very large. Choose matching image folders and annotations/original/spots archives. Extract the archives and point COCO to the resulting JSON files. Image names may be relative to the dataset folder or the shared image root. Do not use vehicle annotations. No local dataset download is performed.

## Colab

Open parking_spaces_colab.ipynb in Colab. Choose a GPU runtime and place the backend and data in Drive. Edit the paths in the notebook. Use at least three independent physical parking scenes. Fill the generated scene template with a shared ID for every camera view of the same lot. Review the assignment against the dataset documentation. Enable dataset and pretrained-weight downloads only if desired.

The notebook audits data, displays annotations, prepares grouped splits, trains both models, evaluates validation and test data, exports checkpoints and checks the backend loaders. Enable DOWNLOAD_RESULTS to download the export and report archives. Use fresh output directories when rerunning.

Start with YOLO11n-seg and YOLO11n-cls, batch 8, 640-pixel segmentation and 224-pixel classification. Reduce batch size if GPU memory is exhausted. Colab GPU availability and runtime limits vary. Training time and storage depend on the selected subset.

## Dataset and split rules

The audit validates image decoding and dimensions, metadata, normalized polygon bounds and occupancy labels. It crops to annotationsRectangle when supplied. Images with invalid annotations are excluded in full to avoid treating unlabelled bays as background. Missing images, missing annotations, invalid polygons, out-of-region annotations and orphan references are reported in dataset_audit.json. Unreadable JSON or duplicate image paths stop the run.

The scene map groups dataset/subset keys by physical site. All views of a site stay in one split. A seed controls assignment. Optional --test-dataset and --val-dataset hold out complete datasets when sufficient independent scenes remain. Review split_manifest.json and class balance. Dataset test results are not CCTV results.

## CLI

Run from backend. Use the notebook for actual training. These commands also support local inspection of already available files.

~~~powershell
.\venv\Scripts\python.exe -m pip install -r requirements-training.txt
.\venv\Scripts\python.exe -m training.parking_spaces.cli inspect --coco C:\data\spots.json --images C:\data\images --report C:\data\audit.json --scene-template C:\data\scenes.json
~~~

Fill every value in the scene template before preparation. Example keys pklot/ufpr04 and pklot/ufpr05 may share the same site ID if they view the same lot. Use actual scene information for all mappings.

~~~powershell
.\venv\Scripts\python.exe -m training.parking_spaces.cli visualize --coco C:\data\spots.json --images C:\data\images --output C:\data\examples
.\venv\Scripts\python.exe -m training.parking_spaces.cli prepare --coco C:\data\spots.json --images C:\data\images --scene-map C:\data\scenes.json --output training_data\prepared
~~~

Training and evaluation commands are in the notebook and available through python -m training.parking_spaces.cli --help. Training writes results.csv, training_history.csv, model_configuration.json and weights/best.pt in each run directory. Evaluation writes metrics.json, Ultralytics plots, mask overlays or classification confusion_matrix.csv. Use --split val or --split test and a new --report-dir.

## Export and inference

The backend uses PyTorch .pt checkpoints. Export copies the selected best weights. Check the exported files through the actual backend loaders.

~~~powershell
.\venv\Scripts\python.exe -m training.parking_spaces.cli export --weights training_runs\bay-segment\weights\best.pt --output models\parking-bays.pt
.\venv\Scripts\python.exe -m training.parking_spaces.cli export --weights training_runs\bay-occupancy\weights\best.pt --output models\bay-occupancy.pt
.\venv\Scripts\python.exe -m training.parking_spaces.cli check-checkpoints --segment models\parking-bays.pt --classifier models\bay-occupancy.pt --image C:\data\frame.jpg
~~~

Set PARKING_SPACE_MODEL_PATH=models/parking-bays.pt and PARKING_SPACE_CLASSIFIER_PATH=models/bay-occupancy.pt in backend/.env, then restart the backend. Paths are relative to backend. The existing vehicle detector and ByteTrack remain unchanged. Migration 0003 is required for persistence and must be reviewed and applied separately. This training workflow never applies migrations.

The segmenter accepts an OpenCV BGR frame. Each result has a normalized polygon and box, a detection confidence and a persistent space ID. The classifier receives a padded bay crop and returns a label and confidence. The pipeline adds temporal confirmation and uncertain states. Single-image predictions cannot establish temporal stability.

## Limitations

Segmentation reports mask mAP at IoU 0.50 and 0.50–0.95, precision, recall and F1. Classification reports per-class and macro precision, recall and F1, accuracy and a true-by-predicted confusion matrix. Ultralytics segmentation confusion plots use boxes. Dataset metrics do not establish accuracy on a new CCTV installation. Validate independently on night footage, shadows, occlusion, unusual viewpoints and moving traffic. Confidence scores are heuristic and require calibration.
