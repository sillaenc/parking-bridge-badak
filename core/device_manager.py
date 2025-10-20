#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
장치 관리자

여러 RS485 장치를 관리하고 상태를 추적하는 매니저 클래스
"""

from typing import List, Optional, Dict
from models.device import Device
import json
from pathlib import Path


class DeviceManager:
    """
    장치 목록 관리 및 CRUD 작업 처리
    """
    
    def __init__(self):
        """장치 관리자 초기화"""
        self._devices: List[Device] = []
        self._device_map: Dict[str, Device] = {}  # addr8 -> Device 매핑
    
    def add_device(self, device: Device) -> bool:
        """
        장치 추가
        
        Args:
            device: 추가할 장치 객체
            
        Returns:
            성공 여부
        """
        if device.addr8 in self._device_map:
            return False
        
        self._devices.append(device)
        self._device_map[device.addr8] = device
        return True
    
    def remove_device(self, addr8: str) -> bool:
        """
        장치 제거
        
        Args:
            addr8: 제거할 장치의 주소
            
        Returns:
            성공 여부
        """
        if addr8 not in self._device_map:
            return False
        
        device = self._device_map[addr8]
        self._devices.remove(device)
        del self._device_map[addr8]
        return True
    
    def get_device(self, addr8: str) -> Optional[Device]:
        """
        주소로 장치 조회
        
        Args:
            addr8: 장치 주소
            
        Returns:
            장치 객체 또는 None
        """
        return self._device_map.get(addr8)
    
    def get_all_devices(self) -> List[Device]:
        """모든 장치 목록 반환"""
        return self._devices.copy()
    
    def get_enabled_devices(self) -> List[Device]:
        """활성화된 장치만 반환"""
        return [dev for dev in self._devices if dev.enabled]
    
    def get_devices_by_group(self, group: str) -> List[Device]:
        """
        그룹별 장치 조회
        
        Args:
            group: 그룹명
            
        Returns:
            해당 그룹의 장치 목록
        """
        return [dev for dev in self._devices if dev.group == group]
    
    def clear(self):
        """모든 장치 제거"""
        self._devices.clear()
        self._device_map.clear()
    
    def get_statistics(self) -> dict:
        """
        전체 장치 통계 반환
        
        Returns:
            통계 딕셔너리
        """
        total = len(self._devices)
        online = sum(1 for d in self._devices if d.connection_state.value == 'online')
        error = sum(1 for d in self._devices if d.status.has_error())
        warning = sum(1 for d in self._devices if d.status.has_warning())
        
        total_commands = sum(d.total_commands for d in self._devices)
        total_success = sum(d.success_count for d in self._devices)
        total_errors = sum(d.error_count for d in self._devices)
        
        success_rate = (total_success / total_commands * 100) if total_commands > 0 else 0.0
        
        return {
            'total_devices': total,
            'online_devices': online,
            'error_devices': error,
            'warning_devices': warning,
            'total_commands': total_commands,
            'success_count': total_success,
            'error_count': total_errors,
            'success_rate': success_rate,
        }
    
    def save_to_file(self, filepath: str) -> bool:
        """
        장치 목록을 JSON 파일로 저장
        
        Args:
            filepath: 저장할 파일 경로
            
        Returns:
            성공 여부
        """
        try:
            data = {
                'devices': [dev.to_dict() for dev in self._devices]
            }
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            
            return True
        except Exception as e:
            print(f"ERROR: 파일 저장 실패 - {e}")
            return False
    
    def load_from_file(self, filepath: str) -> bool:
        """
        JSON 파일에서 장치 목록 불러오기
        
        Args:
            filepath: 불러올 파일 경로
            
        Returns:
            성공 여부
        """
        try:
            path = Path(filepath)
            if not path.exists():
                return False
            
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            self.clear()
            
            for dev_dict in data.get('devices', []):
                device = Device.from_dict(dev_dict)
                self.add_device(device)
            
            return True
        except Exception as e:
            print(f"ERROR: 파일 불러오기 실패 - {e}")
            return False
    
    def import_from_csv(self, filepath: str) -> int:
        """
        CSV 파일에서 장치 목록 가져오기
        
        CSV 형식: addr8,alias,group,enabled
        예: 0033ED4A,A구역-01,A구역,true
        
        Args:
            filepath: CSV 파일 경로
            
        Returns:
            가져온 장치 수
        """
        try:
            import csv
            
            count = 0
            with open(filepath, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    addr8 = row.get('addr8', '').strip()
                    if not addr8 or len(addr8) != 8:
                        continue
                    
                    # 이미 존재하는 장치는 건너뛰기
                    if addr8 in self._device_map:
                        continue
                    
                    device = Device(
                        addr8=addr8,
                        alias=row.get('alias', '').strip(),
                        group=row.get('group', '').strip(),
                        enabled=row.get('enabled', 'true').lower() == 'true',
                    )
                    
                    if self.add_device(device):
                        count += 1
            
            return count
        except Exception as e:
            print(f"ERROR: CSV 가져오기 실패 - {e}")
            return 0
    
    def export_to_csv(self, filepath: str) -> bool:
        """
        장치 목록을 CSV 파일로 내보내기
        
        Args:
            filepath: CSV 파일 경로
            
        Returns:
            성공 여부
        """
        try:
            import csv
            
            with open(filepath, 'w', encoding='utf-8', newline='') as f:
                fieldnames = ['addr8', 'alias', 'group', 'enabled']
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                
                writer.writeheader()
                for device in self._devices:
                    writer.writerow({
                        'addr8': device.addr8,
                        'alias': device.alias,
                        'group': device.group,
                        'enabled': str(device.enabled).lower(),
                    })
            
            return True
        except Exception as e:
            print(f"ERROR: CSV 내보내기 실패 - {e}")
            return False


