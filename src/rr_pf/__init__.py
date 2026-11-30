"""RR-PF: exact rational numbers and rational intervals that enclose them."""
from .core import MNE, as_fraction, exact_sum, kahan_sum
from .errors import CSRValidationError, IntervalDomainError, InvalidInputError
from .oracle import ExactCSR, csr_matvec_exact

__all__ = [
    "MNE",
    "as_fraction",
    "kahan_sum",
    "exact_sum",
    "ExactCSR",
    "csr_matvec_exact",
    "CSRValidationError",
    "IntervalDomainError",
    "InvalidInputError",
]
__version__ = "3.1.2"
