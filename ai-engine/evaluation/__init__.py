"""Evaluation metrics for the RiskCast baseline/trained providers."""
from dataclasses import asdict, dataclass


@dataclass
class BinaryMetrics:
    precision: float
    recall: float
    f1: float
    false_positive_rate: float
    false_negative_rate: float
    accuracy: float
    support_positive: int
    support_negative: int

    def as_dict(self):
        return asdict(self)


def confusion_counts(y_true, y_pred):
    tp = sum(1 for t, p in zip(y_true, y_pred) if t == 1 and p == 1)
    fp = sum(1 for t, p in zip(y_true, y_pred) if t == 0 and p == 1)
    tn = sum(1 for t, p in zip(y_true, y_pred) if t == 0 and p == 0)
    fn = sum(1 for t, p in zip(y_true, y_pred) if t == 1 and p == 0)
    return tp, fp, tn, fn


def evaluate_binary(y_true, y_pred) -> BinaryMetrics:
    tp, fp, tn, fn = confusion_counts(y_true, y_pred)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    fpr = fp / (fp + tn) if fp + tn else 0.0
    fnr = fn / (fn + tp) if fn + tp else 0.0
    acc = (tp + tn) / max(1, tp + fp + tn + fn)
    return BinaryMetrics(round(precision, 4), round(recall, 4), round(f1, 4),
                         round(fpr, 4), round(fnr, 4), round(acc, 4),
                         tp + fn, tn + fp)
