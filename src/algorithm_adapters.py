"""
算法适配器层
为所有缓存算法提供统一接口
"""

from alg.lru import LRUCache
from alg.lfu import LFUCache
from alg.lrfu import LRFUCache
from alg.S3FIFO import S3FIFO
from alg.LeCaR import LeCaR
from alg.Cacheus import Cacheus
from alg.hill import HillReplacer
from alg.expert import CacheContext, layer1_process_request, create_initial_partitions
from alg.lhd import LHDCache


class BaseAdapter:
    """适配器基类"""
    
    def __init__(self, algorithm_name):
        self.algorithm_name = algorithm_name
        self.cache = None
        self.hits = 0
        self.misses = 0
        self.total_requests = 0
    
    def process(self, data_item):
        """处理单个数据项（子类实现）"""
        raise NotImplementedError
    
    def get_stats(self):
        """获取统计信息"""
        return {
            'algorithm': self.algorithm_name,
            'hits': self.hits,
            'misses': self.misses,
            'total_requests': self.total_requests,
            'hit_rate': self.hits / self.total_requests if self.total_requests > 0 else 0.0
        }


class LRUAdapter(BaseAdapter):
    """LRU 算法适配器"""
    
    def __init__(self, capacity=94825):
        super().__init__('LRU')
        self.cache = LRUCache(capacity)
    
    def process(self, data_item):
        """LRU 接受完整字典"""
        self.cache.access_item(data_item)
        self.total_requests = self.cache.total_access
        self.hits = self.cache.hit_count
        self.misses = self.total_requests - self.hits


class LFUAdapter(BaseAdapter):
    """LFU 算法适配器"""
    
    def __init__(self, capacity=94825):
        super().__init__('LFU')
        self.cache = LFUCache(capacity)
    
    def process(self, data_item):
        """LFU 接受完整字典"""
        self.cache.access_item(data_item)
        self.total_requests = self.cache.total_access
        self.hits = self.cache.hit_count
        self.misses = self.total_requests - self.hits


class LRFUAdapter(BaseAdapter):
    """LRFU 算法适配器"""
    
    def __init__(self, capacity=94825, control=1e-3):
        super().__init__('LRFU')
        self.cache = LRFUCache(control=control, limit=capacity)
    
    def process(self, data_item):
        """LRFU 使用字典协议"""
        obj_id = data_item['obj_id']
        self.total_requests += 1
        
        # 检查是否命中
        if obj_id in self.cache:
            _ = self.cache[obj_id]  # 触发 __getitem__，更新CRF
            self.hits += 1
        else:
            self.cache[obj_id] = data_item  # 触发 __setitem__
            self.misses += 1


class S3FIFOAdapter(BaseAdapter):
    """S3-FIFO 算法适配器"""
    
    def __init__(self, capacity=94825):
        super().__init__('S3-FIFO')
        self.cache = S3FIFO(capacity)
    
    def process(self, data_item):
        """S3-FIFO 只需要 obj_id"""
        self.cache.read(data_item['obj_id'])
        self.total_requests = self.cache.hits + self.cache.misses
        self.hits = self.cache.hits
        self.misses = self.cache.misses


class LeCaRAdapter(BaseAdapter):
    """LeCaR 算法适配器"""
    
    def __init__(self, capacity=94825):
        super().__init__('LeCaR')
        self.cache = LeCaR(capacity)
    
    def process(self, data_item):
        """LeCaR 需要 obj_id"""
        op, evicted = self.cache.request(data_item['obj_id'])
        self.total_requests = self.cache.hits + self.cache.misses
        self.hits = self.cache.hits
        self.misses = self.cache.misses


class CacheusAdapter(BaseAdapter):
    """Cacheus 算法适配器"""
    
    def __init__(self, capacity=94825):
        super().__init__('Cacheus')
        self.cache = Cacheus(capacity)
    
    def process(self, data_item):
        """Cacheus 需要 obj_id 和可选的 timestamp"""
        op, evicted = self.cache.request(data_item['obj_id'], data_item['timestamp'])
        self.total_requests = self.cache.hits + self.cache.misses
        self.hits = self.cache.hits
        self.misses = self.cache.misses


class HillCacheAdapter(BaseAdapter):
    """Hill-Cache 算法适配器"""
    
    def __init__(self, capacity=10000, **kwargs):
        super().__init__('Hill')
        # Hill-Cache有大量参数，这里使用默认值
        # 用户可以通过kwargs传入自定义参数
        default_params = {
            'init_half': 16.0,
            'hit_point': 1.0,
            'max_points_bits': 6,
            'ghost_size_ratio': 4.0,
            'lambda_param': 1.0,
            'simulator_ratio': 0.67,
            'top_ratio': 0.05,
            'delta_bound': 0.01,
            'mru_threshold': 64,
            'minimal_update_size': 10000
        }
        # 更新默认参数
        default_params.update(kwargs)
        
        self.cache = HillReplacer(
            buffer_size=capacity,
            **default_params
        )

    def process(self, data_item):
        """Hill-Cache 需要 obj_id"""
        # HillReplacer的接口是 access
        hit = self.cache.access(data_item['obj_id'])

        self.total_requests += 1
        if hit:
            self.hits += 1
        else:
            self.misses += 1


class ExpertAdapter(BaseAdapter):
    """Expert (Mosaic-Cache) 算法适配器"""

    def __init__(self, capacity=10000, **kwargs):
        super().__init__('Expert')
        # Expert算法使用CacheContext管理状态
        # window_size 是一个重要参数，这里设为默认值
        window_size = kwargs.get('window_size', 10000)
        self.cache = CacheContext(
            total_capacity_items=capacity,
            window_size=window_size
        )
        # 需要手动创建初始分区
        initial_partitions = create_initial_partitions(self.cache)
        for p in initial_partitions:
            self.cache.expert_partitions[p.partition_id] = p

    def process(self, data_item):
        """Expert 需要一个包含 obj_id, timestamp, obj_size 的字典"""
        request = {
            "obj_id": str(data_item['obj_id']),
            "timestamp": data_item['timestamp'],
            "obj_size": data_item['obj_size']  # obj_size单位是字节，转换为KB
        }
        
        # Expert的接口是调用全局函数 layer1_process_request
        hit, _ = layer1_process_request(request, self.cache)
        
        self.total_requests += 1
        if hit:
            self.hits += 1
        else:
            self.misses += 1


class LHDAdapter(BaseAdapter):
    """LHD (Least Hit Density) 算法适配器"""
    
    def __init__(self, capacity=94825):
        super().__init__('LHD')
        # LHD 使用字节作为容量单位，假设每个对象平均 1KB
        # 或者直接使用项数乘以平均大小
        byte_capacity = capacity * 1024  # 转换为字节
        self.cache = LHDCache(
            capacity=byte_capacity,
            associativity=64,
            admissions=8
        )
    
    def process(self, data_item):
        """LHD 需要 obj_id, obj_size 和可选的 app_id"""
        hit = self.cache.request(
            obj_id=data_item['obj_id'],
            size=data_item['obj_size'],
            app_id=0,  # 可以根据需要从 obj_id 派生
            timestamp=data_item['timestamp']
        )
        
        self.total_requests += 1
        if hit:
            self.hits += 1
        else:
            self.misses += 1


# ==================== 适配器工厂 ====================
class AdapterFactory:
    """适配器工厂，用于创建不同算法的适配器"""
    
    ADAPTERS = {
        'lru': LRUAdapter,
        'lfu': LFUAdapter,
        'lrfu': LRFUAdapter,
        's3fifo': S3FIFOAdapter,
        'lecar': LeCaRAdapter,
        'cacheus': CacheusAdapter,
        'hill': HillCacheAdapter,
        'expert': ExpertAdapter,
        'lhd': LHDAdapter
    }

    @staticmethod
    def create(algorithm_name, capacity, **kwargs):
        """
        工厂方法，创建指定算法的适配器实例
        
        参数:
            algorithm_name (str): 算法名称 (e.g., 'lru', 'lfu')
            capacity (int): 缓存容量
            **kwargs: 其他算法特定参数
        
        返回:
            BaseAdapter: 适配器实例
        """
        adapter_class = AdapterFactory.ADAPTERS.get(algorithm_name.lower())
        if not adapter_class:
            raise ValueError(f"未知的算法: {algorithm_name}")
        
        # 将capacity和其他参数传递给构造函数
        return adapter_class(capacity=capacity, **kwargs)
    
    @classmethod
    def list_algorithms(cls):
        """列出所有支持的算法"""
        return list(cls.ADAPTERS.keys())


# ==================== 示例使用 ====================
if __name__ == "__main__":
    print("支持的缓存算法:")
    for i, algo in enumerate(AdapterFactory.list_algorithms(), 1):
        print(f"  {i}. {algo.upper()}")
    
    # 示例：创建 LRU 适配器并测试
    print("\n测试 LRU 适配器:")
    adapter = AdapterFactory.create('lru', capacity=100)
    
    # 模拟数据
    test_data = [
        {'obj_id': 1, 'timestamp': 0, 'obj_size': 4096, 'obj_size_kb': 4.0, 'next_access_vtime': 10, 'has_next_access': 1},
        {'obj_id': 2, 'timestamp': 1, 'obj_size': 8192, 'obj_size_kb': 8.0, 'next_access_vtime': 20, 'has_next_access': 1},
        {'obj_id': 1, 'timestamp': 2, 'obj_size': 4096, 'obj_size_kb': 4.0, 'next_access_vtime': 30, 'has_next_access': 1},
        {'obj_id': 3, 'timestamp': 3, 'obj_size': 2048, 'obj_size_kb': 2.0, 'next_access_vtime': 40, 'has_next_access': 1},
    ]
    
    for item in test_data:
        adapter.process(item)
    
    stats = adapter.get_stats()
    print(f"  总请求: {stats['total_requests']}")
    print(f"  命中: {stats['hits']}")
    print(f"  未命中: {stats['misses']}")
    print(f"  命中率: {stats['hit_rate']:.2%}")

