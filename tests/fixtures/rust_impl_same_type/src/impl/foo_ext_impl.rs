use crate::{traits::Baz, FooImpl};
#[async_trait::async_trait]
impl Baz for FooImpl { fn baz(&self) {} }
