"""API routers."""

from .agent import make_router as make_agent_routes
from .asset_animation import router as asset_animation_router
from .asset_inspection import router as asset_inspection_router
from .cad import router as cad_router
from .code_model import router as code_model_router
from .collections import router as collections_router
from .copilot import router as copilot_router
from .folder_listings import router as folder_listings_router
from .gltf import router as gltf_router
from .impostors import router as impostors_router
from .labels import router as labels_router
from .mesh_tools import router as mesh_tools_router
from .models import router as models_router
from .organize import router as organize_router
from .piece_edits import router as piece_edits_router
from .products import router as products_router
from .roots import router as roots_router
from .spatial import router as spatial_router
from .status import router as status_router
from .texture import router as texture_router
from .rooms import router as rooms_router
from .variants import router as variants_router

ROUTERS = [status_router, roots_router, models_router, mesh_tools_router, collections_router, folder_listings_router, organize_router, cad_router,
           piece_edits_router, copilot_router, asset_inspection_router, asset_animation_router, spatial_router, gltf_router, texture_router, code_model_router,
           impostors_router, rooms_router, variants_router, labels_router, products_router]
