class CacheEntry {
    String id; // 数据ID
    int freq;  // 访问频率

    CacheEntry(String id) {
        this.id = id;
        this.freq = 0;
    }
}
