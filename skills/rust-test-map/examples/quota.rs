//! 額度必須全數核發或全數拒絕。申請零額度無效。
//! An allocation is all-or-nothing. A zero-size request is invalid.
use std::sync::atomic::{AtomicUsize, Ordering};

struct Quota(AtomicUsize);

impl Quota {
    fn new(capacity: usize) -> Self {
        Self(AtomicUsize::new(capacity))
    }

    fn claim(&self, amount: usize) -> bool {
        amount != 0
            && self
                .0
                .fetch_update(Ordering::Relaxed, Ordering::Relaxed, |left| {
                    left.checked_sub(amount)
                })
                .is_ok()
    }

    fn left(&self) -> usize {
        self.0.load(Ordering::Relaxed)
    }
}

#[cfg(test)]
mod tests {
    use super::Quota;
    use std::sync::Barrier;
    use std::thread;

    #[test]
    fn exact_fit_and_rejected_claims() {
        for (capacity, request, granted, remainder) in [
            (0, 1, false, 0),
            (4, 0, false, 4),
            (4, 3, true, 1),
            (4, 4, true, 0),
            (4, 5, false, 4),
            (usize::MAX, usize::MAX, true, 0),
        ] {
            let quota = Quota::new(capacity);
            assert_eq!(
                (quota.claim(request), quota.left()),
                (granted, remainder),
                "capacity={capacity}, request={request}"
            );
        }
    }

    #[test]
    fn every_prefix_agrees_with_a_small_ledger() {
        // 列舉四次申請的所有組合，每次申請 0 到 4 個單位。
        // Enumerate all four-step histories with requests in 0..=4.
        for capacity in 0..=5 {
            for history in 0..5usize.pow(4) {
                let quota = Quota::new(capacity);
                let mut spent = 0;
                let mut code = history;
                for step in 0..4 {
                    let request = code % 5;
                    code /= 5;
                    let allowed = request > 0 && spent + request <= capacity;
                    if allowed {
                        spent += request;
                    }
                    assert_eq!(
                        (quota.claim(request), quota.left() + spent),
                        (allowed, capacity),
                        "capacity={capacity}, history={history}, step={step}"
                    );
                }
            }
        }
    }

    #[test]
    fn eight_workers_compete_for_three_units() {
        let quota = Quota::new(3);
        let start = Barrier::new(8);
        let granted = thread::scope(|scope| {
            let mut handles = Vec::new();
            for _ in 0..8 {
                handles.push(scope.spawn(|| {
                    start.wait();
                    quota.claim(1)
                }));
            }
            handles
                .into_iter()
                .map(|job| job.join().expect("worker panicked"))
                .filter(|&ok| ok)
                .count()
        });
        assert_eq!((granted, quota.left()), (3, 0));
    }
}
