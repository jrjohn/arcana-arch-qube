use crate::r#impl::foo_impl::FooImpl;
pub struct QuxImpl { foo: FooImpl }
impl QuxImpl { pub fn new() -> Self { Self { foo: FooImpl { n: 0 } } } }
