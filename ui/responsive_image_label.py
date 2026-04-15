from PyQt5.QtWidgets import QLabel
from PyQt5.QtCore import Qt, QSize
from PyQt5.QtGui import QPixmap


class ResponsiveImageLabel(QLabel):
    """
    响应式图片标签 - 图片大小随容器大小变化
    """
    def __init__(self, pixmap=None, min_size=200, max_size=800, parent=None):
        super().__init__(parent)
        self._original_pixmap = pixmap
        self._min_size = min_size
        self._max_size = max_size
        self._aspect_ratio = 1.0
        
        if pixmap and not pixmap.isNull():
            self._aspect_ratio = pixmap.width() / pixmap.height()
            self.setPixmap(self._scale_pixmap(pixmap))
        
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(min_size, min_size)
    
    def setPixmap(self, pixmap):
        """设置原始图片并保持宽高比"""
        self._original_pixmap = pixmap
        if pixmap and not pixmap.isNull():
            self._aspect_ratio = pixmap.width() / pixmap.height()
        super().setPixmap(self._scale_pixmap(pixmap))
    
    def pixmap(self):
        """返回原始图片"""
        return self._original_pixmap
    
    def _scale_pixmap(self, pixmap):
        """根据当前大小缩放图片"""
        if not pixmap or pixmap.isNull():
            return pixmap
            
        # 获取当前可用空间
        available_size = self.size()
        
        # 计算缩放后的尺寸，保持宽高比
        scaled_size = self._calculate_scaled_size(
            pixmap.size(), 
            available_size, 
            self._min_size, 
            self._max_size
        )
        
        if scaled_size.width() <= 0 or scaled_size.height() <= 0:
            return pixmap
        
        # 使用高质量缩放
        return pixmap.scaled(
            scaled_size,
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation
        )
    
    def _calculate_scaled_size(self, original_size, available_size, min_size, max_size):
        """计算缩放后的尺寸"""
        orig_width = original_size.width()
        orig_height = original_size.height()
        avail_width = available_size.width()
        avail_height = available_size.height()
        
        if orig_width <= 0 or orig_height <= 0:
            return QSize(min_size, min_size)
        
        # 考虑到可能的边距，稍微减少可用空间
        margin = 10
        avail_width = max(0, avail_width - margin)
        avail_height = max(0, avail_height - margin)
        
        # 计算缩放比例
        width_ratio = avail_width / orig_width
        height_ratio = avail_height / orig_height
        scale_ratio = min(width_ratio, height_ratio)
        
        # 计算目标尺寸
        target_width = int(orig_width * scale_ratio)
        target_height = int(orig_height * scale_ratio)
        
        # 应用最小和最大限制
        target_width = max(min_size, min(target_width, max_size))
        target_height = max(min_size, min(target_height, max_size))
        
        # 确保宽高比正确
        if orig_width > orig_height:
            target_height = int(target_width / (orig_width / orig_height))
        elif orig_height > orig_width:
            target_width = int(target_height * (orig_width / orig_height))
            
        # 再次确保在限制范围内
        target_width = max(min_size, min(target_width, max_size))
        target_height = max(min_size, min(target_height, max_size))
        
        return QSize(target_width, target_height)
    
    def resizeEvent(self, event):
        """当容器大小改变时重新缩放图片"""
        if self._original_pixmap and not self._original_pixmap.isNull():
            scaled_pixmap = self._scale_pixmap(self._original_pixmap)
            super().setPixmap(scaled_pixmap)
        super().resizeEvent(event)
    
    def minimumSizeHint(self):
        """返回最小尺寸提示"""
        return QSize(self._min_size, self._min_size)
    
    def sizeHint(self):
        """返回推荐尺寸"""
        if self._original_pixmap and not self._original_pixmap.isNull():
            # 尝试返回与原始图片相同宽高比的尺寸
            width = min(400, self._max_size)  # 默认宽度
            height = int(width / self._aspect_ratio)
            height = min(height, self._max_size)
            return QSize(width, height)
        return QSize(self._min_size, self._min_size)