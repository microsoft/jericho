# Copyright (C) 2018 Microsoft Corporation

# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU General Public License
# as published by the Free Software Foundation; either version 2
# of the License, or (at your option) any later version.

# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.

# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301, USA.

from setuptools import setup
from distutils.core import setup
import os.path, sys
import subprocess

BASEPATH = os.path.dirname(os.path.abspath(__file__))
FROTZPATH = os.path.join(BASEPATH, 'frotz')
subprocess.check_call(['make', 'clean'], cwd=FROTZPATH)
subprocess.check_call(['make', 'library', '-j', '4'], cwd=FROTZPATH)

frotz_c_lib = 'jericho/libfrotz.so'
if not os.path.isfile(frotz_c_lib):
    print('ERROR: Unable to find required library %s.'%(frotz_c_lib))
    sys.exit(1)

exec(open('jericho/version.py').read())
with open(os.path.join(BASEPATH, 'README.md'), encoding='utf-8') as readme:
    long_description = readme.read()

setup(name='jericho',
    version=__version__,
    install_requires=open('requirements.txt').readlines(),
    description='A python interface to text-based adventure games.',
    long_description=long_description,
    long_description_content_type='text/markdown',
    author='Matthew Hausknecht',
    packages=['jericho'],
    python_requires='>=3.9',
    include_package_data=True,
    test_suite='pytest',
    tests_require=[
        'pytest',
    ],
    package_dir={'jericho': 'jericho'},
    package_data={'jericho': ['libfrotz.so', 'clubfloyd_verb_counts.json']},
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: GNU General Public License v2 or later (GPLv2+)",
        "Operating System :: POSIX :: Linux",
    ]
)
