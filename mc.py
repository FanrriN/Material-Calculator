from typing import Dict, List, Optional, Union, Tuple, Set
import json
import os
import math
from collections import defaultdict
from enum import Enum

from mcdreforged.api.all import *

# 插件元数据
PLUGIN_METADATA = {
    'id': 'material_calculator',
    'version': '1.1.0',
    'name': 'Material Calculator',
    'description': '计算合成物品所需材料的数量，支持多级配方和循环合成检测',
    'author': 'Deepsick',
    'link': 'https://github.com/FanrriN/material_calculator'
}

# 常量定义
PREFIX = '!!mc'
DATA_FILE = os.path.join('config', 'material_calculator', 'recipes.json')
CONVERSION_FILE = os.path.join('config', 'material_calculator', 'conversions.json')

class MaterialType(Enum):
    """材料类型枚举"""
    BASIC = 1      # 基础材料
    CRAFTABLE = 2  # 可合成材料
    CONVERSION = 3 # 可转换材料

class Recipe:
    """
    配方类，表示一个合成配方
    """
    def __init__(self, name: str, output_count: int, materials: Dict[str, int]):
        self.name = name
        self.output_count = output_count
        self.materials = materials
    
    def to_dict(self) -> dict:
        """将配方转换为字典格式"""
        return {
            'name': self.name,
            'output_count': self.output_count,
            'materials': self.materials
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> 'Recipe':
        """从字典创建配方实例"""
        return cls(data['name'], data['output_count'], data['materials'])
    
    def __eq__(self, other):
        if not isinstance(other, Recipe):
            return False
        return (self.name == other.name and 
                self.output_count == other.output_count and 
                self.materials == other.materials)

class ConversionGroup:
    """
    可转换材料组，表示可以相互转换的材料
    """
    def __init__(self, materials: Set[str]):
        self.materials = materials
        self.conversion_rates = {}  # 转换率 {material: {target: rate}}
    
    def add_conversion(self, from_material: str, to_material: str, rate: float):
        """添加转换率"""
        if from_material not in self.conversion_rates:
            self.conversion_rates[from_material] = {}
        self.conversion_rates[from_material][to_material] = rate
    
    def get_conversion_rate(self, from_material: str, to_material: str) -> Optional[float]:
        """获取转换率"""
        if (from_material in self.conversion_rates and 
            to_material in self.conversion_rates[from_material]):
            return self.conversion_rates[from_material][to_material]
        return None
    
    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            'materials': list(self.materials),
            'conversion_rates': self.conversion_rates
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> 'ConversionGroup':
        """从字典创建实例"""
        group = cls(set(data['materials']))
        group.conversion_rates = data.get('conversion_rates', {})
        return group

class RecipeManager:
    """
    配方管理器，负责配方的存储、加载和管理
    """
    def __init__(self, server: PluginServerInterface):
        self.server = server
        self.recipes: Dict[str, List[Recipe]] = defaultdict(list)
        self.conversion_groups: List[ConversionGroup] = []
        self.data_file = DATA_FILE
        self.conversion_file = CONVERSION_FILE
    
    def load_data(self):
        """加载配方和转换组数据"""
        self.load_recipes()
        self.load_conversion_groups()
    
    def save_data(self):
        """保存配方和转换组数据"""
        self.save_recipes()
        self.save_conversion_groups()
    
    def load_recipes(self):
        """从文件加载配方数据"""
        try:
            if os.path.exists(self.data_file):
                with open(self.data_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.recipes.clear()
                    for item_name, recipe_list in data.items():
                        self.recipes[item_name] = [Recipe.from_dict(recipe_data) for recipe_data in recipe_list]
                self.server.logger.info(f"已加载 {len(self.recipes)} 个物品的配方")
            else:
                self.server.logger.info("配方文件不存在，将创建新文件")
        except Exception as e:
            self.server.logger.error(f"加载配方文件失败: {e}")
    
    def save_recipes(self):
        """保存配方数据到文件"""
        try:
            os.makedirs(os.path.dirname(self.data_file), exist_ok=True)
            data = {}
            for item_name, recipe_list in self.recipes.items():
                data[item_name] = [recipe.to_dict() for recipe in recipe_list]
            
            with open(self.data_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            self.server.logger.error(f"保存配方文件失败: {e}")
    
    def load_conversion_groups(self):
        """加载转换组数据"""
        try:
            if os.path.exists(self.conversion_file):
                with open(self.conversion_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.conversion_groups = [ConversionGroup.from_dict(group_data) for group_data in data]
                self.server.logger.info(f"已加载 {len(self.conversion_groups)} 个转换组")
            else:
                self.server.logger.info("转换组文件不存在，将创建新文件")
        except Exception as e:
            self.server.logger.error(f"加载转换组文件失败: {e}")
    
    def save_conversion_groups(self):
        """保存转换组数据"""
        try:
            os.makedirs(os.path.dirname(self.conversion_file), exist_ok=True)
            data = [group.to_dict() for group in self.conversion_groups]
            
            with open(self.conversion_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            self.server.logger.error(f"保存转换组文件失败: {e}")
    
    def add_recipe(self, recipe: Recipe) -> Tuple[bool, str]:
        """添加一个新配方"""
        # 检查是否已存在相同配方
        for existing_recipe in self.recipes[recipe.name]:
            if existing_recipe == recipe:
                return False, "配方已存在"
        
        self.recipes[recipe.name].append(recipe)
        
        # 检查是否形成循环依赖/转换关系
        self._check_and_create_conversions(recipe)
        
        self.save_data()
        return True, "配方添加成功"
    
    def _check_and_create_conversions(self, new_recipe: Recipe):
        """检查新配方是否形成转换关系并创建转换组"""
        for material in new_recipe.materials:
            if material in self.recipes:
                for existing_recipe in self.recipes[material]:
                    # 检查是否存在相互转换：A → B 和 B → A
                    if new_recipe.name in existing_recipe.materials:
                        # 找到转换关系，创建或添加到转换组
                        self._add_to_conversion_group(new_recipe.name, material)
    
    def _add_to_conversion_group(self, material1: str, material2: str):
        """将材料添加到转换组"""
        # 查找是否已存在包含这些材料的转换组
        found_groups = []
        for group in self.conversion_groups:
            if material1 in group.materials or material2 in group.materials:
                found_groups.append(group)
        
        if found_groups:
            # 合并所有相关的组
            main_group = found_groups[0]
            for group in found_groups[1:]:
                main_group.materials.update(group.materials)
                main_group.conversion_rates.update(group.conversion_rates)
                self.conversion_groups.remove(group)
            
            main_group.materials.add(material1)
            main_group.materials.add(material2)
        else:
            # 创建新转换组
            new_group = ConversionGroup({material1, material2})
            self.conversion_groups.append(new_group)
        
        self.save_conversion_groups()
    
    def get_conversion_group(self, material: str) -> Optional[ConversionGroup]:
        """获取材料所在的转换组"""
        for group in self.conversion_groups:
            if material in group.materials:
                return group
        return None
    
    def get_material_type(self, material: str) -> MaterialType:
        """获取材料类型"""
        if self.get_conversion_group(material):
            return MaterialType.CONVERSION
        elif material in self.recipes:
            return MaterialType.CRAFTABLE
        else:
            return MaterialType.BASIC
    
    def remove_recipe(self, item_name: str, index: Optional[int] = None) -> bool:
        """删除配方"""
        if item_name not in self.recipes:
            return False
        
        if index is None:
            del self.recipes[item_name]
            self.save_data()
            return True
        else:
            if 1 <= index <= len(self.recipes[item_name]):
                del self.recipes[item_name][index - 1]
                if len(self.recipes[item_name]) == 0:
                    del self.recipes[item_name]
                self.save_data()
                return True
            return False
    
    def get_recipes(self, item_name: str) -> List[Recipe]:
        """获取指定物品的所有配方"""
        return self.recipes.get(item_name, [])
    
    def get_all_recipes(self) -> Dict[str, List[Recipe]]:
        """获取所有配方"""
        return dict(self.recipes)

class MaterialCalculator:
    """
    材料计算器，负责计算多级合成所需的材料
    """
    def __init__(self, recipe_manager: RecipeManager):
        self.recipe_manager = recipe_manager
        self.max_depth = 20  # 最大递归深度防止无限循环
    
    def calculate_materials(self, target_item: str, target_count: int) -> Dict[str, int]:
        """
        计算合成目标物品所需的基础材料
        """
        requirements = defaultdict(int)
        requirements[target_item] = target_count
        
        changed = True
        iterations = 0
        
        while changed and iterations < self.max_depth:
            changed = False
            iterations += 1
            
            new_requirements = defaultdict(int)
            
            for item, count in requirements.items():
                material_type = self.recipe_manager.get_material_type(item)
                
                if material_type == MaterialType.CONVERSION:
                    # 可转换材料，直接保留
                    new_requirements[item] += count
                elif material_type == MaterialType.CRAFTABLE:
                    # 可合成材料，进一步分解
                    changed = True
                    recipes = self.recipe_manager.get_recipes(item)
                    
                    if recipes:
                        # 使用第一个配方（可以扩展为选择最优）
                        recipe = recipes[0]
                        batches = math.ceil(count / recipe.output_count)
                        
                        for material, material_count in recipe.materials.items():
                            new_requirements[material] += batches * material_count
                else:
                    # 基础材料，直接保留
                    new_requirements[item] += count
            
            requirements = new_requirements
        
        return dict(requirements)
    
    def calculate_detailed_materials(self, target_item: str, target_count: int, 
                                   current_level: int = 0, visited: Set[str] = None,
                                   current_path: List[str] = None) -> List[Tuple[int, str, int, List[str], MaterialType]]:
        """
        计算详细的材料需求，包括多级关系
        """
        if visited is None:
            visited = set()
        if current_path is None:
            current_path = []
        
        # 防止无限递归
        if current_level >= self.max_depth or target_item in visited:
            return [(current_level, target_item, target_count, current_path + [target_item], 
                    self.recipe_manager.get_material_type(target_item))]
        
        results = []
        new_visited = visited | {target_item}
        new_path = current_path + [target_item]
        
        material_type = self.recipe_manager.get_material_type(target_item)
        
        if material_type == MaterialType.CONVERSION:
            # 可转换材料，停止分解
            results.append((current_level, target_item, target_count, new_path, material_type))
        elif material_type == MaterialType.CRAFTABLE:
            # 可合成材料，继续分解
            recipes = self.recipe_manager.get_recipes(target_item)
            
            if recipes:
                # 使用第一个配方
                recipe = recipes[0]
                batches = math.ceil(target_count / recipe.output_count)
                actual_output = batches * recipe.output_count
                
                results.append((current_level, target_item, actual_output, new_path, material_type))
                
                # 递归计算材料需求
                for material, material_count in recipe.materials.items():
                    material_needed = batches * material_count
                    sub_results = self.calculate_detailed_materials(
                        material, material_needed, current_level + 1, new_visited, new_path
                    )
                    results.extend(sub_results)
            else:
                results.append((current_level, target_item, target_count, new_path, material_type))
        else:
            # 基础材料
            results.append((current_level, target_item, target_count, new_path, material_type))
        
        return results
    
    def calculate_with_alternatives(self, target_item: str, target_count: int) -> Dict[str, List[Dict[str, Union[str, int]]]]:
        """
        计算材料需求，包括替代材料选项
        """
        detailed_results = self.calculate_detailed_materials(target_item, target_count)
        result_dict = defaultdict(list)
        
        for level, material, amount, path, material_type in detailed_results:
            if material_type == MaterialType.CONVERSION:
                # 对于可转换材料，提供所有替代选项
                conversion_group = self.recipe_manager.get_conversion_group(material)
                if conversion_group:
                    alternatives = []
                    for alt_material in conversion_group.materials:
                        if alt_material != material:
                            # 计算转换率（这里需要根据实际配方计算）
                            conversion_rate = self._calculate_conversion_rate(material, alt_material)
                            if conversion_rate:
                                alt_amount = math.ceil(amount * conversion_rate)
                                alternatives.append({
                                    'name': alt_material,
                                    'count': alt_amount,
                                    'rate': conversion_rate
                                })
                    
                    result_dict[material].append({
                        'amount': amount,
                        'type': 'conversion',
                        'alternatives': alternatives,
                        'level': level,
                        'path': path
                    })
            else:
                result_dict[material].append({
                    'amount': amount,
                    'type': 'basic' if material_type == MaterialType.BASIC else 'craftable',
                    'level': level,
                    'path': path
                })
        
        return dict(result_dict)
    
    def _calculate_conversion_rate(self, from_material: str, to_material: str) -> Optional[float]:
        """计算材料转换率"""
        # 这里需要根据实际配方计算转换率
        # 简化实现：假设常见转换率
        conversion_rates = {
            ('铁锭', '铁块'): 1/9,
            ('铁块', '铁锭'): 9,
            ('铁锭', '铁粒'): 1/9,
            ('铁粒', '铁锭'): 9,
            ('金锭', '金块'): 1/9,
            ('金块', '金锭'): 9,
        }
        
        return conversion_rates.get((from_material, to_material))

class MaterialCalculatorPlugin:
    """
    主插件类
    """
    def __init__(self):
        self.recipe_manager: Optional[RecipeManager] = None
        self.calculator: Optional[MaterialCalculator] = None
    
    def on_load(self, server: PluginServerInterface, old):
        """插件加载时调用"""
        self.recipe_manager = RecipeManager(server)
        self.calculator = MaterialCalculator(self.recipe_manager)
        
        self.recipe_manager.load_data()
        self.register_commands(server)
        
        server.logger.info("材料计算插件已加载")
    
    def on_unload(self, server: PluginServerInterface):
        """插件卸载时调用"""
        self.recipe_manager.save_data()
        server.logger.info("材料计算插件已卸载")
    
    def register_commands(self, server: PluginServerInterface):
        """注册所有命令"""
        # 主命令 !!MC
        server.register_command(
            Literal(PREFIX).
            runs(lambda src: self.show_help(src)).
            then(
                Literal('add').
                runs(lambda src: self.show_add_help(src)).
                then(
                    GreedyText('args').
                    runs(lambda src, ctx: self.add_recipe(src, ctx['args']))
                )
            ).
            then(
                Literal('del').
                runs(lambda src: self.show_del_help(src)).
                then(
                    Text('item_name').
                    runs(lambda src, ctx: self.delete_recipe(src, ctx['item_name'])).
                    then(
                        Integer('index').
                        runs(lambda src, ctx: self.delete_recipe(src, ctx['item_name'], ctx['index']))
                    )
                )
            ).
            then(
                Literal('list').
                runs(lambda src: self.list_recipes(src)).
                then(
                    Text('item_name').
                    runs(lambda src, ctx: self.list_recipes(src, ctx['item_name']))
                )
            ).
            then(
                Literal('cal').
                runs(lambda src: self.show_cal_help(src)).
                then(
                    Text('item_name').
                    then(
                        Integer('count').
                        runs(lambda src, ctx: self.calculate_materials(src, ctx['item_name'], ctx['count']))
                    )
                )
            )
        )
    
    def show_help(self, source: CommandSource):
        """显示主帮助信息"""
        help_msg = [
            "§6=== 材料计算插件帮助 ===",
            f"§b{PREFIX} add §7- 添加新配方",
            f"§b{PREFIX} del §7- 删除配方",
            f"§b{PREFIX} list §7- 列出所有配方",
            f"§b{PREFIX} cal §7- 计算材料需求",
            "§e输入具体命令查看详细用法，如: §b!!MC add§e"
        ]
        source.reply("\n".join(help_msg))
    
    def show_add_help(self, source: CommandSource):
        """显示添加配方帮助"""
        help_msg = [
            "§6=== 添加配方用法 ===",
            "§b!!MC add <物品名> <产出数量> <材料1> <数量1> [材料2 数量2 ...]",
            "§7示例: §b!!MC add 木棍 4 木板 1",
            "§7示例: §b!!MC add 梯子 3 木棍 7"
        ]
        source.reply("\n".join(help_msg))
    
    def show_del_help(self, source: CommandSource):
        """显示删除配方帮助"""
        help_msg = [
            "§6=== 删除配方用法 ===",
            "§b!!MC del <物品名> §7- 删除该物品的所有配方",
            "§b!!MC del <物品名> <序号> §7- 删除指定序号的配方",
            "§7使用 §b!!MC list <物品名> §7查看具体序号"
        ]
        source.reply("\n".join(help_msg))
    
    def show_cal_help(self, source: CommandSource):
        """显示计算材料帮助"""
        help_msg = [
            "§6=== 计算材料用法 ===",
            "§b!!MC cal <物品名> <数量>",
            "§7示例: §b!!MC cal 梯子 2"
        ]
        source.reply("\n".join(help_msg))
    
    def add_recipe(self, source: CommandSource, args: str):
        """添加配方命令处理"""
        if not source.has_permission(3):
            source.reply("§c你需要至少3级权限来添加配方")
            return
        
        args_list = args.split()
        if len(args_list) < 3:
            self.show_add_help(source)
            return
        
        try:
            item_name = args_list[0]
            output_count = int(args_list[1])
            
            materials = {}
            material_args = args_list[2:]
            if len(material_args) % 2 != 0:
                source.reply("§c材料参数格式错误，需要成对的材料名和数量")
                return
            
            for i in range(0, len(material_args), 2):
                material_name = material_args[i]
                material_count = int(material_args[i + 1])
                materials[material_name] = material_count
            
            recipe = Recipe(item_name, output_count, materials)
            success, message = self.recipe_manager.add_recipe(recipe)
            
            if success:
                source.reply(f"§a成功添加配方: §b{output_count}个{item_name} §a需要: ")
                for mat, count in materials.items():
                    source.reply(f"  §7- §b{count}个{mat}")
                
                # 检查是否创建了转换组
                conversion_group = self.recipe_manager.get_conversion_group(item_name)
                if conversion_group:
                    source.reply(f"§e检测到可转换材料: {', '.join(conversion_group.materials)}")
            else:
                source.reply(f"§c{message}")
                
        except ValueError:
            source.reply("§c数量参数必须是数字")
        except Exception as e:
            source.reply(f"§c添加配方时出错: {e}")
    
    def delete_recipe(self, source: CommandSource, item_name: str, index: Optional[int] = None):
        """删除配方命令处理"""
        if not source.has_permission(3):
            source.reply("§c你需要至少3级权限来删除配方")
            return
        
        recipes = self.recipe_manager.get_recipes(item_name)
        
        if index is None:
            if self.recipe_manager.remove_recipe(item_name):
                source.reply(f"§a已删除所有 §b{item_name} §a的配方")
            else:
                source.reply(f"§c找不到 §b{item_name} §c的配方")
        else:
            if 1 <= index <= len(recipes):
                if self.recipe_manager.remove_recipe(item_name, index):
                    source.reply(f"§a已删除 §b{item_name} §a的第 §b{index} §a个配方")
                else:
                    source.reply("§c删除配方失败")
            else:
                source.reply(f"§c序号 §b{index} §c无效，请输入1-{len(recipes)}之间的数字")
    
    def list_recipes(self, source: CommandSource, item_name: Optional[str] = None):
        """列出配方命令处理"""
        if item_name:
            recipes = self.recipe_manager.get_recipes(item_name)
            if recipes:
                source.reply(f"§6=== §b{item_name} §6的配方 ===")
                for i, recipe in enumerate(recipes, 1):
                    source.reply(f"§e[{i}] §b{recipe.output_count}个{item_name} §7需要:")
                    for material, count in recipe.materials.items():
                        source.reply(f"  §7- §b{count}个{material}")
            else:
                source.reply(f"§c找不到 §b{item_name} §c的配方")
        else:
            all_recipes = self.recipe_manager.get_all_recipes()
            if all_recipes:
                source.reply("§6=== 所有配方 ===")
                for item_name, recipes in all_recipes.items():
                    material_type = self.recipe_manager.get_material_type(item_name)
                    type_str = "基础" if material_type == MaterialType.BASIC else \
                              "可合成" if material_type == MaterialType.CRAFTABLE else "可转换"
                    source.reply(f"§b{item_name} §7- §e{len(recipes)}个配方 §7- §a{type_str}")
            else:
                source.reply("§c还没有添加任何配方")
    
    def calculate_materials(self, source: CommandSource, item_name: str, count: int):
        """计算材料需求命令处理"""
        recipes = self.recipe_manager.get_recipes(item_name)
        if not recipes:
            source.reply(f"§c找不到 §b{item_name} §c的配方")
            return
        
        # 计算详细材料需求
        detailed_results = self.calculator.calculate_detailed_materials(item_name, count)
        
        # 显示计算结果
        source.reply(f"§6=== 合成 §b{count}个{item_name} §6所需材料 ===")
        
        current_level = -1
        for level, material, amount, path, material_type in detailed_results:
            if level != current_level:
                current_level = level
                indent = "  " * level
                level_name = "基础" if material_type == MaterialType.BASIC else \
                           "可合成" if material_type == MaterialType.CRAFTABLE else "可转换"
                source.reply(f"§7{indent}第{level+1}级材料 ({level_name}):")
            
            indent = "  " * (level + 1)
            path_str = " → ".join(path)
            
            if material_type == MaterialType.CONVERSION:
                # 显示可转换材料的替代选项
                conversion_group = self.recipe_manager.get_conversion_group(material)
                if conversion_group:
                    alternatives = []
                    for alt_material in conversion_group.materials:
                        if alt_material != material:
                            conversion_rate = self.calculator._calculate_conversion_rate(material, alt_material)
                            if conversion_rate:
                                alt_amount = math.ceil(amount * conversion_rate)
                                alternatives.append(f"{alt_amount}个{alt_material}")
                    
                    if alternatives:
                        source.reply(f"§7{indent}§b{amount}个{material} §7或: {', '.join(alternatives)}")
                    else:
                        source.reply(f"§7{indent}§b{amount}个{material}")
            else:
                source.reply(f"§7{indent}§b{amount}个{material}")
        
        # 显示总计的基础材料
        total_materials = self.calculator.calculate_materials(item_name, count)
        source.reply("§6=== 总计基础材料 ===")
        
        for material, amount in total_materials.items():
            material_type = self.recipe_manager.get_material_type(material)
            if material_type == MaterialType.BASIC:
                source.reply(f"§7- §b{amount}个{material}")
            elif material_type == MaterialType.CONVERSION:
                # 对于可转换材料，显示所有选项
                conversion_group = self.recipe_manager.get_conversion_group(material)
                if conversion_group:
                    alternatives = []
                    for alt_material in conversion_group.materials:
                        if alt_material != material:
                            conversion_rate = self.calculator._calculate_conversion_rate(material, alt_material)
                            if conversion_rate:
                                alt_amount = math.ceil(amount * conversion_rate)
                                alternatives.append(f"{alt_amount}个{alt_material}")
                    
                    if alternatives:
                        source.reply(f"§7- §b{amount}个{material} §7或: {', '.join(alternatives)}")
                    else:
                        source.reply(f"§7- §b{amount}个{material}")

# 插件实例
plugin = MaterialCalculatorPlugin()

def on_load(server: PluginServerInterface, old):
    plugin.on_load(server, old)

def on_unload(server: PluginServerInterface):
    plugin.on_unload(server)
