use crate::FooImpl;
pub(crate) async fn create(d: &FooImpl, x: u32) -> u32 { d.n + x }
