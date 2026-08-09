import torch

# Workaround: this GPU/driver/cuDNN combo produces intermittent CUDA faults
# (illegal memory access / misaligned address / CUDNN_STATUS_EXECUTION_FAILED)
# specifically in gurulearn's frozen-backbone VGG16 + multiprocess DataLoader
# training path. Disabling cuDNN's convolution kernels (falls back to PyTorch's
# native conv implementation, still on GPU, just slower) confirmed stable across
# repeated runs. Remove this line if a driver/cuDNN update resolves the root cause.
torch.backends.cudnn.enabled = False

from gurulearn import ImageClassifier


def main():
    clf = ImageClassifier()

    # Train from the directory structure: ./train/{class_name}/*.jpg, ./test/{class_name}/*.jpg
    # 3352 training images -> gurulearn auto-picks "vgg16" (dataset_size < 5000) since no
    # model_name is given. Pass model_name="vgg16" explicitly if you want that locked in.
    model, history = clf.train(
        train_dir="./train",
        test_dir="./test",
        epochs=15,
        batch_size=32,
        save_path="model.pth",
    )

    # clf.model is already the freshly trained model in memory, so no need to clf.load() it
    # back in this same process. To reuse it in a *different* script/session later:
    #   clf2 = ImageClassifier()
    #   clf2.load("model.pth", model_name="vgg16")   # must match the architecture used above

    # predict() returns a list of (class_name, probability) tuples, top_k of them
    predictions = clf.predict("31.jpg", top_k=3)
    for class_name, probability in predictions:
        print(f"{class_name}: {probability:.4f}")

    # Note: this version of gurulearn has no export_onnx() method - dropped.


if __name__ == "__main__":
    main()
