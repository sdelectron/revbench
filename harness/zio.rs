#![no_std]
// Lua 5.4.8 default x64 ZIO ABI. See LUA-NOTICE.
use core::ffi::c_void;
use core::ptr;
type Reader=unsafe extern "C" fn(*mut c_void,*mut c_void,*mut usize)->*const u8;
#[repr(C)]
pub struct Stream { n:usize, p:*const u8, read:Reader, data:*mut c_void, state:*mut c_void }

#[no_mangle]
pub unsafe extern "C" fn luaZ_init(state:*mut c_void,z:*mut Stream,read:Reader,data:*mut c_void) {
    ptr::write(z,Stream{n:0,p:ptr::null(),read,data,state});
}
#[no_mangle]
pub unsafe extern "C" fn luaZ_fill(z:*mut Stream)->i32 {
    let mut len=0;
    let p=((*z).read)((*z).state,(*z).data,&mut len);
    if p.is_null() || len==0 {return -1;}
    (*z).n=len-1;
    (*z).p=p.add(1);
    *p as i32
}
#[no_mangle]
pub unsafe extern "C" fn luaZ_read(z:*mut Stream,mut dst:*mut u8,mut count:usize)->usize {
    while count>0 {
        if (*z).n==0 {
            if luaZ_fill(z)<0 {break;}
            (*z).n+=1;
            (*z).p=(*z).p.sub(1);
        }
        let n=count.min((*z).n);
        ptr::copy_nonoverlapping((*z).p,dst,n);
        (*z).p=(*z).p.add(n);
        (*z).n-=n;
        dst=dst.add(n);
        count-=n;
    }
    count
}
