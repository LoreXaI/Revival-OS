// RX mappings are modelled by a unique address per slot. The helper bodies
// come from the driver. DMA success, ordering and buffers are synthetic.
enum { DMA_TO_DEVICE, DMA_FROM_DEVICE };
static struct sk_buff slots[8][128];
static bool live[8][128];
static int barriers, mapped, unmapped;
static unsigned fail_at, map_error_at;

static u32 address(int i, int j)
{
    return 0x10000u + (u32)(128 * i + j) * sizeof(mock_skb.data);
}

static struct sk_buff *allocate_rx(struct rx_queue *q)
{
    int i = q->index, j = q->rx_used_desc;

    assert(!buffers[i][j] && !live[i][j]);
    assert(!(rx[i][j].cmd_sts & BUFFER_OWNED_BY_DMA));
    ++alloc_attempts;
    if (fails || alloc_attempts == fail_at)
        return NULL;
    ++refs;
    return &slots[i][j];
}

static u32 map_rx(struct rx_queue *q, int j, char *ptr, int size, int direction)
{
    int i = q->index;

    assert(direction == DMA_FROM_DEVICE && size == (int)sizeof(mock_skb.data));
    assert(!live[i][j] && ptr == slots[i][j].data);
    assert(q->rx_used_desc == (j + 1) % 128);
    if (map_error_at && alloc_attempts == map_error_at)
        return UINT32_MAX;
    ++mapped;
    live[i][j] = true;
    return address(i, j);
}

static void unmap_rx(u32 addr, int size, int direction)
{
    if (direction == DMA_TO_DEVICE)
        return;
    unsigned slot = (addr - 0x10000u) / sizeof(mock_skb.data);
    int i = slot / 128, j = slot % 128;

    assert(slot < 1024 && live[i][j] && !buffers[i][j]);
    assert(addr == address(i, j) && size == (int)sizeof(mock_skb.data));
    assert(!(rx[i][j].cmd_sts & BUFFER_OWNED_BY_DMA));
    live[i][j] = false;
    ++unmapped;
}

static void barrier_rx(struct rx_queue *q, int j)
{
    int i = q->index;

    assert(buffers[i][j] == &slots[i][j]);
    if (map_error_at && alloc_attempts == map_error_at)
        assert(!live[i][j] && rx[i][j].buf_ptr == UINT32_MAX);
    else
        assert(live[i][j] && rx[i][j].buf_ptr == address(i, j));
    assert(rx[i][j].buf_size == sizeof(mock_skb.data));
    assert(!!(rx[i][j].cmd_sts & BUFFER_OWNED_BY_DMA) == (barriers & 1));
    ++barriers;
}

#undef dma_unmap_single
#undef dma_map_single
#undef netdev_alloc_skb
#undef wmb
#define dma_unmap_single(d,ptr,size,dir) unmap_rx(ptr,size,dir)
#define dma_map_single(d,ptr,size,dir) map_rx(rxq,rx,ptr,size,dir)
#define netdev_alloc_skb(...) allocate_rx(rxq)
#define wmb() barrier_rx(rxq,rx)
