//! Live numbers for the cockpit: processor, memory, disks and network.
use serde::Serialize;
use std::mem::size_of;
use std::time::Instant;
use windows::Wdk::System::SystemInformation::{NtQuerySystemInformation, SystemProcessorPerformanceInformation};
use windows::Win32::NetworkManagement::IpHelper::{FreeMibTable, GetIfTable2, MIB_IF_TABLE2};
use windows::Win32::Storage::FileSystem::{GetDiskFreeSpaceExW, GetDriveTypeW, GetLogicalDrives};
use windows::Win32::System::SystemInformation::{GlobalMemoryStatusEx, MEMORYSTATUSEX};
use windows::Win32::System::WindowsProgramming::SYSTEM_PROCESSOR_PERFORMANCE_INFORMATION;
use windows::core::HSTRING;

const FIXED_DRIVE: u32 = 3;
const UP: i32 = 1;

#[derive(Default)]
pub struct Meters {
    cores: Vec<(i64, i64)>, // idle and total time of each core
    network: Option<(Instant, u64, u64)>,
}

#[derive(Serialize)]
pub struct Drive {
    pub name: String,
    pub free: u64,
    pub total: u64,
}

#[derive(Serialize)]
pub struct Reading {
    pub processor: f64,
    pub cores: Vec<f64>,
    pub memory: u32,
    pub memory_total: u64,
    pub drives: Vec<Drive>,
    pub down: u64, // bytes per second
    pub up: u64,
}

impl Meters {
    pub fn read(&mut self) -> Reading {
        let cores = self.cores();
        let (down, up) = self.network();
        let mut memory = MEMORYSTATUSEX { dwLength: size_of::<MEMORYSTATUSEX>() as u32, ..Default::default() };
        let _ = unsafe { GlobalMemoryStatusEx(&mut memory) };
        Reading {
            processor: cores.iter().sum::<f64>() / cores.len().max(1) as f64,
            cores,
            memory: memory.dwMemoryLoad,
            memory_total: memory.ullTotalPhys,
            drives: drives(),
            down,
            up,
        }
    }

    /// How busy each core was since the last reading, 0 to 1.
    fn cores(&mut self) -> Vec<f64> {
        let mut raw = [SYSTEM_PROCESSOR_PERFORMANCE_INFORMATION::default(); 64];
        let mut size = 0;
        let result = unsafe {
            NtQuerySystemInformation(SystemProcessorPerformanceInformation, raw.as_mut_ptr().cast(), size_of_val(&raw) as u32, &mut size)
        };
        if result.is_err() {
            return Vec::new();
        }
        let count = size as usize / size_of::<SYSTEM_PROCESSOR_PERFORMANCE_INFORMATION>();
        // The kernel time contains the idle time.
        let now: Vec<(i64, i64)> = raw[..count].iter().map(|c| (c.IdleTime, c.KernelTime + c.UserTime)).collect();
        let before = std::mem::replace(&mut self.cores, now);
        self.cores.iter().enumerate().map(|(i, (idle, total))| {
            let (old_idle, old_total) = before.get(i).copied().unwrap_or((*idle, *total));
            let time = total - old_total;
            if time <= 0 { 0. } else { (1. - (idle - old_idle) as f64 / time as f64).clamp(0., 1.) }
        }).collect()
    }

    fn network(&mut self) -> (u64, u64) {
        let (mut down, mut up) = (0, 0);
        unsafe {
            let mut table: *mut MIB_IF_TABLE2 = std::ptr::null_mut();
            if GetIfTable2(&mut table).is_err() || table.is_null() {
                return (0, 0);
            }
            let rows = std::slice::from_raw_parts((*table).Table.as_ptr(), (*table).NumEntries as usize);
            // Bit 1: a real network card. Virtual ones would count the same data again.
            for row in rows.iter().filter(|r| r.InterfaceAndOperStatusFlags._bitfield & 1 == 1 && r.OperStatus.0 == UP) {
                down += row.InOctets;
                up += row.OutOctets;
            }
            FreeMibTable(table as _);
        }
        let now = Instant::now();
        let before = self.network.replace((now, down, up));
        let Some((then, old_down, old_up)) = before else { return (0, 0) };
        let seconds = (now - then).as_secs_f64().max(0.1);
        ((down.saturating_sub(old_down) as f64 / seconds) as u64, (up.saturating_sub(old_up) as f64 / seconds) as u64)
    }
}

pub fn drives() -> Vec<Drive> {
    let letters = unsafe { GetLogicalDrives() };
    (0..26u8).filter(|i| letters >> i & 1 == 1).filter_map(|i| {
        let name = (b'A' + i) as char;
        let root = HSTRING::from(format!("{name}:\\"));
        let (mut free, mut total) = (0, 0);
        unsafe {
            if GetDriveTypeW(&root) != FIXED_DRIVE {
                return None;
            }
            GetDiskFreeSpaceExW(&root, Some(&mut free), Some(&mut total), None).ok()?;
        }
        Some(Drive { name: name.to_string(), free, total })
    }).collect()
}

/// The spoken answer to "how is my PC?".
pub fn report(reading: &Reading) -> String {
    let drives: Vec<String> = reading.drives.iter().map(|d| format!("{} has {} gigabytes free", d.name, d.free >> 30)).collect();
    format!("The processor is at {:.0} percent and the memory at {} percent. Drive {}.", reading.processor * 100., reading.memory, drives.join(", drive "))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn numbers_make_sense() {
        let mut meters = Meters::default();
        meters.read();
        std::thread::sleep(std::time::Duration::from_millis(300));
        let r = meters.read();
        assert!(!r.cores.is_empty() && (0. ..=1.).contains(&r.processor));
        assert!(r.memory > 0 && r.memory <= 100);
        assert!(r.drives.iter().any(|d| d.name == "C" && d.free < d.total));
        println!("{}", report(&r));
    }
}
